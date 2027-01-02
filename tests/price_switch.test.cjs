// Node-level interaction checks; not a browser/layout test.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const code = fs.readFileSync(path.join(__dirname, '../product_ui.py'), 'utf8')
  .split('PRICE_MODE_SCRIPT = r"""')[1].split('"""')[0];

function harness(history = {state:null}) {
  history.replaceState = state => { history.state = state; };
  const window = {addEventListener(name, fn) { this[name] = fn; }};
  const nodes = ['item','total','item','total'].map(mode => ({dataset:{priceMode:mode},hidden:mode==='total'}));
  const root = {dataset:{},querySelectorAll:()=>nodes};
  const toggle = {checked:true,addEventListener:(name,fn)=>{toggle[name]=fn;}};
  const control = {hidden:true};
  const status = {
    textContent: 'Sortert etter varepris · uten frakt. 2 av 3 tilbud har kjent totalpris.',
    dataset: {totalStatus: '2 av 3 tilbud har kjent totalpris. Tilbud med ukjent totalpris vises sist.'}
  };
  const row = (name,itemOrder,totalOrder) => ({name, querySelector:()=>({dataset:{itemOrder,totalOrder}})});
  const rows = {children:[row('unknown',0,2),row('paid',1,1),row('free',2,0)],
    appendChild(el) { this.children.splice(this.children.indexOf(el),1); this.children.push(el); }};
  const elements = {'include-shipping':toggle,'shipping-switch-control':control,'price-rows':rows,'price-sort-status':status};
  vm.runInNewContext(code, {history,window,requestAnimationFrame:fn=>fn(),
    document:{querySelector:()=>root,getElementById:id=>elements[id]}});
  return {root,toggle,control,rows,nodes,status,window};
}

test('default is item price even if browser restores a checked input', () => {
  const h=harness();
  assert.equal(h.toggle.checked,false);
  assert.equal(h.control.hidden,false);
  assert.equal(h.root.dataset.priceBasis,'item');
  assert.deepEqual(h.nodes.map(n=>n.hidden),[false,true,false,true]);
});
test('toggle synchronizes hero, row amounts, order and accessible status; can toggle back', () => {
  const h=harness();
  h.toggle.checked=true; h.toggle.change();
  assert.equal(h.root.dataset.priceBasis,'total');
  assert.deepEqual(h.nodes.map(n=>n.hidden),[true,false,true,false]);
  assert.deepEqual(h.rows.children.map(r=>r.name),['free','paid','unknown']);
  assert.equal(h.status.textContent,h.status.dataset.totalStatus);
  h.toggle.checked=false; h.toggle.change();
  assert.deepEqual(h.nodes.map(n=>n.hidden),[false,true,false,true]);
  assert.deepEqual(h.rows.children.map(r=>r.name),['unknown','paid','free']);
  assert.equal(h.status.textContent,'Sortert etter varepris · uten frakt. 2 av 3 tilbud har kjent totalpris.');
});
test('returning to a product restores the chosen order and reconciles browser checkbox restoration', () => {
  const history = {state:{navigationLink:'/kategori/'}};
  const first = harness(history);
  first.toggle.checked = true;
  first.toggle.change();
  assert.equal(history.state.navigationLink,'/kategori/');
  history.state = null;
  first.window.hashchange();
  const returned = harness(history);
  assert.equal(returned.root.dataset.priceBasis,'total');
  assert.deepEqual(returned.rows.children.map(r=>r.name),['free','paid','unknown']);
  returned.toggle.checked = false;
  returned.window.pageshow();
  assert.equal(returned.toggle.checked,true);
  returned.toggle.checked = false;
  returned.toggle.change();
  assert.equal(harness(history).root.dataset.priceBasis,'item');
});

test('unknown shipping still allows expanding and collapsing a long list', () => {
  let focused;
  const rows = {children: Array.from({length: 8}, () => ({
    hidden:false,
    focus() { focused = this; },
    scrollIntoView() {}
  }))};
  rows.querySelector = () => null;
  const countStatus = {textContent:''};
  const more = {
    hidden: true,
    addEventListener(name, fn) { this[name] = fn; },
    setAttribute(name, value) { this[name] = value; },
    focus() { focused = this; },
    scrollIntoView() {}
  };
  const elements = {'price-rows':rows, 'offer-more':more, 'offer-count-status':countStatus};
  const history = {state:null,replaceState(state) { this.state = state; }};
  const window = {addEventListener(name, fn) { this[name] = fn; }};
  const loadPage = () => vm.runInNewContext(code, {history,window,
    document:{querySelector:()=>({}),getElementById:id=>elements[id]}});
  loadPage();
  assert.equal(more.hidden, false);
  assert.equal(rows.children.filter(row=>!row.hidden).length, 6);
  assert.equal(countStatus.textContent, 'Viser 6 av 8 tilbud.');
  assert.equal(focused, undefined);
  more.click();
  assert.equal(focused, rows.children[6]);
  assert.equal(focused.tabIndex, -1);
  assert.equal(countStatus.textContent, 'Viser alle 8 tilbud.');
  assert.equal(more['aria-expanded'], 'true');
  assert.equal(rows.children.filter(row=>!row.hidden).length, 8);
  history.state = null;
  window.hashchange();
  loadPage();
  assert.equal(rows.children.filter(row=>!row.hidden).length, 8);
  more.click();
  assert.equal(more['aria-expanded'], 'false');
  assert.equal(rows.children.filter(row=>!row.hidden).length, 6);
  assert.equal(focused, more);
  assert.equal(countStatus.textContent, 'Viser 6 av 8 tilbud.');
});
test('empty page exits without an interactive toggle', () => {
  assert.doesNotThrow(()=>vm.runInNewContext(code, {document:{querySelector:()=>null,getElementById:()=>null}}));
});
