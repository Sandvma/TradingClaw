const fs = require('fs');
const s = fs.readFileSync('C:/Users/svmal/clawd/logs/dxy.html','utf8');
console.log('len', s.length);
console.log('has __NEXT_DATA__', s.includes('__NEXT_DATA__'));
console.log('has __INITIAL_STATE__', s.includes('__INITIAL_STATE__'));
console.log('has __APOLLO_STATE__', s.includes('__APOLLO_STATE__'));

// Dump nearby snippet around DXY
const idx = s.indexOf('TVC-DXY');
console.log('idx TVC-DXY', idx);
if (idx>=0) console.log(s.slice(Math.max(0, idx-500), idx+500));

// Find any JSON-like price fields
const re = /"(last|lp|price|close|prev_close)"\s*:\s*([-]?[0-9]+(?:\.[0-9]+)?)/g;
let m; let c=0;
while ((m=re.exec(s)) && c<20) { console.log('field', m[1], m[2], 'at', m.index); c++; }
