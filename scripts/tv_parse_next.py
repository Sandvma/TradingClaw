import requests, re, json, sys

def get_next_data(html:str):
    m=re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',html,re.S)
    if not m:
        return None
    return json.loads(m.group(1))

def find_numbers(obj, keys=('last','lp','price','ch','change','chp','change_percent')):
    hits=[]
    def rec(x,path=''):
        if isinstance(x,dict):
            for k,v in x.items():
                p=f'{path}.{k}' if path else k
                if k in keys and isinstance(v,(int,float)):
                    hits.append((p,v))
                rec(v,p)
        elif isinstance(x,list):
            for i,v in enumerate(x):
                rec(v,f'{path}[{i}]')
    rec(obj)
    return hits

url=sys.argv[1]
html=requests.get(url,headers={'User-Agent':'Mozilla/5.0'},timeout=30).text
nd=get_next_data(html)
print('has_next',nd is not None)
if nd:
    hits=find_numbers(nd)
    print('hits',len(hits))
    for h in hits[:50]:
        print(h)
