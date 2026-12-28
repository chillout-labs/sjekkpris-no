"""Existing renderer/compositor adapted to verified daily input; no HTTP or deploy."""
import hashlib,json,os,re,shutil,socket,sys,tempfile,time
from pathlib import Path
from html import escape
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools'),str(ROOT/'tools/catalogue157')]
import build,category_catalog,delivery_candidate,compose_catalogue
from probe import FileCatalogue
from presentation_helpers import _schema,_clean
from tools.daily_catalogue_receiver import product_scope_count

def render(catalogue_path, site_path, maps, baseline_path, *, indexable=False):
 maps=Path(maps)
 raw=Path(catalogue_path).read_bytes()
 work=Path(tempfile.mkdtemp(prefix='render-',dir=Path(site_path).parent))
 # Separate child process: renderer category monkeypatch cannot affect another job.
 network=[]
 def blocked(*a,**kw):
  network.append(1)
  raise RuntimeError('offline build')
 socket.socket=socket.create_connection=blocked
 client=FileCatalogue(json.loads(raw),current_offers=True)
 products=json.loads((maps/'products.json').read_text())['products']
 count=product_scope_count(products,json.loads((maps/'scope.json').read_text())['product_ids'])
 categories=json.loads((maps/'categories.json').read_text())['categories']
 pm={(r['namespace'],r['local_slug']):r for r in products};cm={r['category_id']:r for r in categories}
 assert set(pm)==set(client.products) and len(pm)==count
 assert len(pm)==len(products) and len(cm)==len(categories)
 assert all(re.fullmatch(r'/p/[a-z0-9-]+/', r['registered_url']) for r in products)
 assert len({r['registered_url'] for r in products})==count
 assert all(re.fullmatch(r'/k/[a-z0-9-]+/', r['registered_url']) for r in categories)
 for card in client.catalogue['products']:card['local_name']=pm[(card['namespace'],card['local_slug'])]['approved_display_name']
 for key,detail in client.products.items():detail['identity']['local_name']=pm[key]['approved_display_name']
 nodes=category_catalog.category_index(client.catalogue['products']);assert set(nodes)==set(cm)
 for key,node in nodes.items():
  row=cm[key];assert node['parent']==row['parent_id'] and node['ancestors']+[key]==row['path_ids']
  node.update(name=row['approved_display_name'],slug=row['registered_url'].split('/')[2])
 build.category_index=lambda _:nodes
 received=work/'received';out=Path(site_path)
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
 scope=['sjekkpris-no','test','nb'];base=Path(baseline_path);baseline=Inventory.inventory(base,scope,'baseline')
 # Carry the prior receipt through composition; the job replaces it after final source validation.
 for receipt in ('catalogue-version.json','catalogue-content.json'):
  if (base/receipt).exists():
   shutil.copyfile(base/receipt, received/receipt)
 aliases=compose_catalogue.compose(Inventory,baseline,base,received,out,scope)
 # Private preparation retains noindex and validates the actual registered routes.
 seo=delivery_candidate.prepare(out,navigation_aliases=aliases, indexable=indexable, mutable_pages={p.relative_to(out).as_posix() for p in out.rglob('*.html') if p.relative_to(out).parts[0] in ('p','k','sok','search','kategori') or p.relative_to(out).as_posix()=='index.html'})
 # Aliases remain noindex and canonical to their primary route.
 
 # Prepare sitemap for review while retaining private indexing controls everywhere.
 urls=sorted(set(seo['product_routes'])|set(seo['category_routes']))
 (out/'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join('<url><loc>https://sjekkpris.no'+u+'</loc></url>' for u in urls)+'</urlset>')
 final=Inventory.inventory(out,scope,'candidate');delivery_candidate.preservation(baseline,final,navigation_aliases=aliases)
 index=json.loads((out/'search-index.json').read_text());assert len(index)==count
 assert set(seo['product_routes'])==set(byurl)
 assert set(seo['category_routes'])=={r['registered_url'] for r in categories}
 for row in products:
  key=(row['namespace'],row['local_slug']);p=out/row['registered_url'].strip('/')/'index.html';text=p.read_text()
  schema=json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>',text).group(1))
  assert schema['name']==row['approved_display_name'] and schema['url']=='https://sjekkpris.no'+row['registered_url']
  assert escape(row['approved_display_name']) in text
  if key in client.presented_without_offers:assert 'offers' not in schema and 'sp-offers' not in text and '/go/' not in text
  else:assert bool(schema.get('offers')) == bool(_schema(row['approved_display_name'],row['registered_url'],comparison=client.products[key]).get('offers'))
 for alias in aliases:assert (out/alias).read_bytes()==(out/('sok/index.html' if alias=='search/index.html' else 'k/index.html')).read_bytes()
 if not indexable:
  for p in out.rglob('*.html'):assert any('noindex' in x.lower() for x in delivery_candidate.Page(p.read_text()).robots),p

 assert not network
 shutil.rmtree(work)
 return {'products':len(index),'with_price':sum(r['price'] is not None for r in index),'render_seconds':render}

if __name__ == '__main__':
 import argparse
 p=argparse.ArgumentParser()
 p.add_argument('--catalogue',required=True);p.add_argument('--site',required=True)
 p.add_argument('--maps',required=True);p.add_argument('--baseline',required=True)
 p.add_argument('--indexable',action='store_true')
 a=p.parse_args()
 render(a.catalogue,a.site,a.maps,a.baseline,indexable=a.indexable)
