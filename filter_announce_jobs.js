const fs = require('fs');
const path = require('path');
const p = path.join(process.env.USERPROFILE, '.clawdbot', 'cron', 'jobs.json');
let j = JSON.parse(fs.readFileSync(p,'utf8'));
// Filter out jobs with delivery.mode === 'announce'
if (Array.isArray(j.jobs)) {
  j.jobs = j.jobs.filter(job => !(job.delivery && job.delivery.mode === 'announce'));
}
fs.writeFileSync(p, JSON.stringify(j, null, 2));
console.log('Filtered out announce jobs, remaining count:', j.jobs.length);