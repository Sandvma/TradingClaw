(async()=>{
  const url=process.argv[2];
  const res=await fetch(url,{headers:{'user-agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36'}});
  const html=await res.text();
  console.log('status',res.status,'html_len',html.length);
  const startTag = '<script id="__NEXT_DATA__" type="application/json">';
  const i = html.indexOf(startTag);
  if(i<0){console.log('no __NEXT_DATA__'); return;}
  const j = html.indexOf('</script>', i + startTag.length);
  const jsonText = html.slice(i + startTag.length, j);
  let data;
  try{data=JSON.parse(jsonText);}catch(e){console.log('json parse err',e.message); return;}

  function walk(o, cb){
    if(!o || typeof o!=='object') return;
    cb(o);
    if(Array.isArray(o)) for(const v of o) walk(v, cb);
    else for(const k of Object.keys(o)) walk(o[k], cb);
  }

  const sym = process.argv[3] || '';
  const hits=[];
  walk(data, (o)=>{
    const ks = Object.keys(o);
    if(ks.includes('symbol') && String(o.symbol).toUpperCase().includes(sym.toUpperCase())) hits.push(o);
    if(ks.includes('s') && String(o.s).toUpperCase().includes(sym.toUpperCase())) hits.push(o);
  });
  console.log('hits',hits.length);
  for(const h of hits.slice(0,10)){
    const out={};
    for(const k of Object.keys(h)){
      if(['symbol','s','ticker','shortName','name','last','lp','ch','chp','change','changePercent','price_change','change_percent','last_price'].includes(k)) out[k]=h[k];
    }
    console.log(out);
  }

  // Also find quote-like objects that have last/change/percent
  const quoteHits=[];
  walk(data,(o)=>{
    if(!o || typeof o!=='object' || Array.isArray(o)) return;
    const ks=Object.keys(o);
    const has = (k)=>ks.includes(k);
    const quoteish = (has('last')||has('lp')||has('last_price')) && (has('change')||has('ch')||has('price_change')||has('changePercent')||has('chp')||has('change_percent'));
    if(quoteish) quoteHits.push(o);
  });
  console.log('quoteish',quoteHits.length);
  // print a few with any DXY mention in nearby fields
  let shown=0;
  for(const q of quoteHits){
    const txt = JSON.stringify(q);
    if(sym && txt.toUpperCase().includes(sym.toUpperCase())){
      console.log('quote match',txt.slice(0,500));
      shown++;
      if(shown>=5) break;
    }
  }
})();
