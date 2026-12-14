import re,sys,json
posts=[];q=None
for f in sys.argv[1:]:
  L=open(f,encoding='utf-8').read().split('\n')
  i=0
  while i<len(L):
    l=L[i]
    if l.startswith('=== '): q=l[4:]; i+=1; continue
    tm=re.compile(r'^(\d+(分|時間|日)|\d{4}/\d{2}/\d{2}|\d+秒)$')
    if re.fullmatch(r'[a-z0-9._]{3,30}',l) and i+2<len(L) and (tm.match(L[i+1]) or tm.match(L[i+2])):
      j=i+1 if tm.match(L[i+1]) else i+2
      t=[];nums=[];k=j+1
      while k<len(L):
        x=L[k]
        if re.fullmatch(r'[a-z0-9._]{3,30}',x) and k+2<len(L) and (tm.match(L[k+1]) or tm.match(L[k+2])): break
        if x.startswith('=== ') or x.startswith('ログインして'): break
        if re.fullmatch(r'\d[\d,]*(\.\d)?万?',x): nums.append(x)
        else:
          if nums: break
          t.append(x)
        k+=1
      def n(s): return float(s.replace(',','').replace('万',''))*(10000 if '万' in s else 1)
      posts.append(dict(q=q,u=l,time=L[j],text='\n'.join(t),likes=n(nums[0]) if nums else 0,rep=n(nums[1]) if len(nums)>1 else 0))
      i=k;continue
    i+=1
seen=set();out=[]
for p in sorted(posts,key=lambda p:-p['likes']):
  key=p['text'][:40]
  if key in seen: continue
  seen.add(key);out.append(p)
json.dump(out,open('posts.json','w'),ensure_ascii=False,indent=1)
for p in out[:int(sys.argv[0] and 60)]:
  print(f"{int(p['likes'])}/{int(p['rep'])} [{p['q']}] {p['u']} {p['time']} | "+p['text'].replace('\n',' / ')[:230])
