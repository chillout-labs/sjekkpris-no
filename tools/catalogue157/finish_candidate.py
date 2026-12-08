"""Private, offline file composition using existing SjekkPris renderer/checks."""
import hashlib,json,os,re,shutil,socket,sys,time
from pathlib import Path
from html import escape
ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT/'site'),str(ROOT/'site/tools'),str(ROOT/'input/receiver')]
from probe import FileCatalogue,PINNED_SHA256,ORIGIN
import build,category_catalog,delivery_candidate,compose_catalogue
from presentation_helpers import _schema,_clean
start=time.perf_counter()
for name,size,digest in [('products.json',57087,'d60c00ed26b5233bc4c756304310b86ec74884a140334567361c2bc083449245'),('categories.json',26533,'bdc3a74795cfdcba1320e6617ec1d7acc8f55e0de2236a64dd671804f9ffb6fd'),('pages-site.tar',10137600,'a109774656b555290cdd92941c9370574ccedb0fedce0dfb7fd9547aab858006')]:
 b=(ROOT/'handoff'/name).read_bytes();assert len(b)==size and hashlib.sha256(b).hexdigest()==digest
raw=(ROOT/'input/receiver/input/catalogue.json').read_bytes();assert hashlib.sha256(raw).hexdigest()==PINNED_SHA256
client=FileCatalogue(json.loads(raw),current_offers=True)
products=json.loads((ROOT/'handoff/products.json').read_text())['products']
categories=json.loads((ROOT/'handoff/categories.json').read_text())['categories']
pm={(r['namespace'],r['local_slug']):r for r in products};cm={r['category_id']:r for r in categories}
assert set(pm)==set(client.products) and len(pm)==157
for card in client.catalogue['products']:card['local_name']=pm[(card['namespace'],card['local_slug'])]['approved_display_name']
for key,detail in client.products.items():detail['identity']['local_name']=pm[key]['approved_display_name']
nodes=category_catalog.category_index(client.catalogue['products']);assert set(nodes)==set(cm)
for key,node in nodes.items():
 row=cm[key];assert node['parent']==row['parent_id'] and node['ancestors']+[key]==row['path_ids']
 node.update(name=row['approved_display_name'],slug=row['registered_url'].split('/')[2])
build.category_index=lambda _:nodes
os.environ['CHILLOUT_ORIGIN']=ORIGIN
network=[]
def blocked(*a,**kw):network.append(1);raise RuntimeError('offline build')
socket.socket=socket.create_connection=blocked
work=ROOT/'complete';work.mkdir(exist_ok=True)
received=work/'received';out=work/'preview'
for p in [received,out]:
 if p.exists():shutil.rmtree(p)
t=time.perf_counter();build.build(client,received,base='/',noindex=True);render=time.perf_counter()-t
replace={'/search/':'/sok/','/kategori/':'/k/'}
for row in products:replace[f"/p/{row['namespace']}/{row['local_slug']}/"]=row['registered_url']
for key,node in nodes.items():replace['/kategori/'+node['slug']+'/']=cm[key]['registered_url']
# Relocate generated pages, then apply longest-first URL substitutions.
for row in products:
 src=received/'p'/row['namespace']/row['local_slug']/'index.html';dest=received/row['registered_url'].strip('/')/'index.html'
 dest.parent.mkdir(parents=True,exist_ok=True);shutil.move(src,dest)
shutil.rmtree(received/'p/catalogue')
shutil.move(received/'kategori',received/'k');shutil.move(received/'search',received/'sok')
byurl={r['registered_url']:r for r in products}
for p in received.rglob('*.html'):
 path='/'+p.relative_to(received).as_posix().removesuffix('index.html')
 text=p.read_text()
 if path in byurl:
  row=byurl[path];detail=client.products[(row['namespace'],row['local_slug'])]
  text=_clean(text,path,row['approved_display_name'],replace,schema=_schema(row['approved_display_name'],path,comparison=detail))
 else:
  for a,b in sorted(replace.items(),key=lambda x:-len(x[0])):text=text.replace(a,b)
  if p.name=='index.html':text=text.replace('</head>',f'<link rel="canonical" href="https://sjekkpris.no{path}"></head>')
 text=re.sub(r'href="(/go/tgt_[^"]+)"',r'href="https://sjekkpris.no\1"',text)
 p.write_text(text)
p=received/'search-index.json';text=p.read_text()
for a,b in sorted(replace.items(),key=lambda x:-len(x[0])):text=text.replace(a,b)
p.write_text(text)
delivery_candidate.prepare(received)
# The existing compositor consumes deterministic local file inventories only.
class Inventory:
 @staticmethod
 def inventory(root,scope,label):
  files=[]
  for p in sorted(Path(root).rglob('*')):
   if p.is_file():
    b=p.read_bytes();files.append(dict(path=p.relative_to(root).as_posix(),bytes=len(b),sha256=hashlib.sha256(b).hexdigest()))
  return dict(files=files,scope=scope,tree_sha256=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest())
scope=['sjekkpris-no','test','nb'];base=ROOT/'handoff/baseline';baseline=Inventory.inventory(base,scope,'baseline')
aliases=compose_catalogue.compose(Inventory,baseline,base,received,out,scope)
# Private preparation retains noindex and validates the actual registered routes.
seo=delivery_candidate.prepare(out,navigation_aliases=aliases)
# Prepare sitemap for review while retaining private indexing controls everywhere.
urls=sorted(set(seo['product_routes'])|set(seo['category_routes']))
(out/'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join('<url><loc>https://sjekkpris.no'+u+'</loc></url>' for u in urls)+'</urlset>')
final=Inventory.inventory(out,scope,'candidate');delivery_candidate.preservation(baseline,final,navigation_aliases=aliases)
index=json.loads((out/'search-index.json').read_text());assert len(index)==157 and sum(r['price'] is not None for r in index)==146
assert set(seo['product_routes'])==set(byurl)
assert set(seo['category_routes'])=={r['registered_url'] for r in categories}
for row in products:
 key=(row['namespace'],row['local_slug']);p=out/row['registered_url'].strip('/')/'index.html';text=p.read_text()
 schema=json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>',text).group(1))
 assert schema['name']==row['approved_display_name'] and schema['url']=='https://sjekkpris.no'+row['registered_url']
 assert escape(row['approved_display_name']) in text
 if key in client.presented_without_offers:assert 'offers' not in schema and 'sp-offers' not in text and '/go/' not in text
 else:assert schema.get('offers')
for alias in aliases:assert (out/alias).read_bytes()==(out/('sok/index.html' if alias=='search/index.html' else 'k/index.html')).read_bytes()
for p in out.rglob('*.html'):assert any('noindex' in x.lower() for x in delivery_candidate.Page(p.read_text()).robots),p
old={f['path']:f for f in baseline['files']};new={f['path']:f for f in final['files']}
assert not set(old)-set(new) and not network
changed=sorted(p for p in old if old[p]!=new[p]);added=sorted(set(new)-set(old));unchanged=sorted(p for p in old if old[p]==new[p])
report=dict(complete_private_candidate=True,source_date='2026-12-04',baseline_date='2026-11-27',products=157,with_purchase_basis=146,without_current_offers=11,categories=57,aliases=sorted(aliases),sitemap_urls=len(urls),all_noindex=True,render_seconds=render,total_seconds=time.perf_counter()-start,network_attempts=0,baseline_files=len(old),candidate_files=len(new),added_files=added,changed_files=changed,unchanged_files=unchanged,removed_files=[],public_publication=False)
(work/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in report.items() if k not in ['changed_files','unchanged_files','aliases']},indent=2))
