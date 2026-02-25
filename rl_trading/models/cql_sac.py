
from typing import Any, Dict, List, Optional, Tuple, Type, Union

import torch
import torch.nn.functional as F
import numpy as np
from stable_baselines3 import SAC
from stable_baselines3.common.buffers import ReplayBuffer
from stable_baselines3.common.noise import ActionNoise
from stable_baselines3.common.type_aliases import GymEnv, Schedule
from stable_baselines3.common.utils import polyak_update


class CQLSAC(SAC):
    """
    Conservative Q-Learning (CQL) based on SAC.
    
    Adds a regularizer to the Q-function loss to penalize high Q-values for 
    actions that are not in the dataset (out-of-distribution).
    
    Paper: https://arxiv.org/abs/2006.04779
    """

    def __init__(
        self,
        policy: Union[str, Type[Any]],
        env: Union[GymEnv, str],
        cql_alpha: float = 1.0,  # Conservatism weight
        **kwargs,
    ):
        super().__init__(policy, env, **kwargs)
        self.cql_alpha = cql_alpha

    def train(self, gradient_steps: int, batch_size: int = 64) -> None:
        # Switch to train mode (this affects batch norm / dropout)
        self.policy.set_training_mode(True)
        
        # Update optimizers learning rate
        optimizers = [self.actor.optimizer, self.critic.optimizer]
        if self.ent_coef_optimizer is not None:
            optimizers.append(self.ent_coef_optimizer)

        # Update learning rate according to lr schedule
        self._update_learning_rate(optimizers)

        ent_coef_losses, ent_coefs = [], []
        actor_losses, critic_losses, cql_losses = [], [], []

        for gradient_step in range(gradient_steps):
            # Sample replay buffer
            replay_data = self.replay_buffer.sample(batch_size, env=self._vec_normalize_env)

            # We need to sample actions from the current policy to compute the CQL loss
            # CQL Loss = alpha * (logsumexp(Q(s, a_random)) - Q(s, a_data))
            # Ideally we check multiple sampled actions.
            
            # --- Entropy Coefficient Resolution ---
            if self.ent_coef_optimizer is not None:
                ent_coef = torch.exp(self.log_ent_coef.detach())
            else:
                ent_coef = self.ent_coef_tensor
            
            ent_coefs.append(ent_coef.item()) # Log it

            # --- Action sampling for CQL ---
            # 1. Random actions (uniform)
            # 2. Current policy actions
            
            # For simplicity, we use the implementation simplified version:
            # Minimize: alpha * E[Q(s, pi(a|s))] - E[Q(s, a_data)]
            # But the full paper uses logsumexp.
            
            # Let's implement a simplified version often used:
            # L_cql = alpha * (mean(Q(s, pi(a|s))) - mean(Q(s, a_data)))
            # If Q(s, pi(a|s)) > Q(s, a_data), we penalize.
            
            # Get current policy action
            actions_pi, log_prob = self.actor.action_log_prob(replay_data.observations)
            
            with torch.no_grad():
                # We don't need target Q here, just the current Q
                pass
            
            # --- Original SAC Update (Critic) ---
            
            # Compute the target Q value
            with torch.no_grad():
                next_actions, next_log_prob = self.actor.action_log_prob(replay_data.next_observations)
                # Compute the next Q-values: min over all critics targets
                next_q_values = torch.cat(
                    self.critic_target(replay_data.next_observations, next_actions),
                    dim=1,
                )
                next_q_values, _ = torch.min(next_q_values, dim=1, keepdim=True)
                # add entropy term
                next_q_values = next_q_values - ent_coef * next_log_prob.reshape(-1, 1)
                # td error + entropy term
                target_q_values = replay_data.rewards + (1 - replay_data.dones) * self.gamma * next_q_values

            # Get current Q-values estimates for the ReplayBuffer actions (a_data)
            current_q_values = self.critic(replay_data.observations, replay_data.actions)

            # Compute SAC Loss (Bellman)
            # Critic loss is mean squared error
            sac_loss = 0.5 * sum([F.mse_loss(current_q, target_q_values) for current_q in current_q_values])

            # --- CQL Auxiliary Loss ---
            # Q(s, pi(a|s))
            # We want to minimize Q values of the current policy actions if they are high
            # but maximize Q values of the data actions.
            
            # We re-compute Q for the policy actions (actions_pi)
            q_values_pi = self.critic(replay_data.observations, actions_pi)
            
            # Concatenate the two q-values (since we have 2 critics usually)
            # q_values_pi is a tuple of tensors
            
            # For each critic, compute CQL loss
            # Loss = alpha * (mean(Q(s, pi)) - mean(Q(s, data)))
            cql_loss_acc = 0
            for i, current_q_data in enumerate(current_q_values):
                current_q_pi = q_values_pi[i]
                
                # We want Q_data to be high, Q_pi to be low (if it's OOD)
                # Actually, strictly CQL minimizes: logsumexp(Q(s, all_a)) - Q(s, a_data)
                # Approximated by: Q(s, a_pi) - Q(s, a_data)
                
                cql_term = torch.mean(current_q_pi) - torch.mean(current_q_data)
                cql_loss_acc += cql_term

            cql_loss = self.cql_alpha * cql_loss_acc
            
            # Total Critic Loss
            critic_loss = sac_loss + cql_loss
            cql_losses.append(cql_loss.item())

            # Optimize the critic
            self.critic.optimizer.zero_grad()
            critic_loss.backward()
            self.critic.optimizer.step()
            critic_losses.append(critic_loss.item())

            # --- Actor Update ---
            # (Same as SAC)
            # We re-sample actions to get the gradients properly
            actions_pi, log_prob = self.actor.action_log_prob(replay_data.observations)
            log_prob = log_prob.reshape(-1, 1)
            
            q_values_pi = torch.cat(self.critic(replay_data.observations, actions_pi), dim=1)
            min_qf_pi, _ = torch.min(q_values_pi, dim=1, keepdim=True)
            
            actor_loss = (ent_coef * log_prob - min_qf_pi).mean()
            actor_losses.append(actor_loss.item())

            self.actor.optimizer.zero_grad()
            actor_loss.backward()
            self.actor.optimizer.step()

            # --- Entropy Coefficient Update ---
            # (Same as SAC)
            if self.ent_coef_optimizer is not None:
                # Important: detach the variable from the graph
                # so we don't change it with other losses
                # see https://github.com/rail-berkeley/softlearning/issues/60
                ent_coef_loss = -(self.log_ent_coef * (log_prob + self.target_entropy).detach()).mean()
                ent_coef_losses.append(ent_coef_loss.item())

                self.ent_coef_optimizer.zero_grad()
                ent_coef_loss.backward()
                self.ent_coef_optimizer.step()

            # --- Polyak averaging for target networks ---
            if gradient_step % self.target_update_interval == 0:
                self._update_target_networks()

        self._n_updates += gradient_steps

        self.logger.record("train/n_updates", self._n_updates, exclude="tensorboard")
        self.logger.record("train/ent_coef", np.mean(ent_coefs))
        self.logger.record("train/actor_loss", np.mean(actor_losses))
        self.logger.record("train/critic_loss", np.mean(critic_losses))
        self.logger.record("train/cql_loss", np.mean(cql_losses))
        self.logger.record("train/ent_coef_loss", np.mean(ent_coef_losses))

    def _update_target_networks(self) -> None:
        polyak_update(self.critic.parameters(), self.critic_target.parameters(), self.tau)
        polyak_update(self.batch_norm_stats, self.batch_norm_stats_target, 1.0)

    def learn_offline(self, total_timesteps: int, callback=None):
        """
        Offline learning loop. Does not interact with the environment.
        """
        self.policy.set_training_mode(True)
        self._setup_learn(total_timesteps, callback)
        
        iterations = total_timesteps // self.gradient_steps
        
        print(f"Starting Offline Training for {total_timesteps} steps ({iterations} iterations)...")
        
        for _ in range(iterations):
            self.train(gradient_steps=self.gradient_steps, batch_size=self.batch_size)
            # self._n_updates += self.gradient_steps # Already updated in train()
            self.logger.dump(step=self._n_updates)
            
        return self

    def populate_buffer(self, data_path: str):
        """
        Load .npz data into the ReplayBuffer.
        """
        print(f"Loading offline data from {data_path}...")
        data = np.load(data_path)
        
        obs = data["observations"]
        actions = data["actions"]
        rewards = data["rewards"]
        next_obs = data["next_observations"]
        dones = data["dones"]
        
        n_samples = len(obs)
        print(f"Found {n_samples} transitions.")
        
        # SB3 ReplayBuffer add() expects single transitions usually, but we can access underlying arrays
        # to speed this up if we are careful. 
        # However, the buffer might be smaller than the dataset.
        
        if n_samples > self.replay_buffer.buffer_size:
            print(f"Warning: Dataset size ({n_samples}) > Buffer size ({self.replay_buffer.buffer_size}). Truncating.")
            n_samples = self.replay_buffer.buffer_size
            
        # Bulk load
        self.replay_buffer.observations[:n_samples] = obs[:n_samples].reshape(self.replay_buffer.observations[:n_samples].shape)
        self.replay_buffer.actions[:n_samples] = actions[:n_samples].reshape(self.replay_buffer.actions[:n_samples].shape)
        self.replay_buffer.rewards[:n_samples] = rewards[:n_samples].reshape(self.replay_buffer.rewards[:n_samples].shape)
        self.replay_buffer.next_observations[:n_samples] = next_obs[:n_samples].reshape(self.replay_buffer.next_observations[:n_samples].shape)
        self.replay_buffer.dones[:n_samples] = dones[:n_samples].reshape(self.replay_buffer.dones[:n_samples].shape)
        
        self.replay_buffer.pos = n_samples
        self.replay_buffer.full = True if n_samples == self.replay_buffer.buffer_size else False
        print("Buffer populated.")
