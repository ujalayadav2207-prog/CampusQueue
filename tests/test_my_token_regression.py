import json, subprocess, textwrap, unittest, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]

HARNESS = r'''
const fs=require('fs');
const scenario=JSON.parse(process.argv[3]);
let fetches=[];
function el(){return {children:[],value:'5',className:'',_text:'',
 set textContent(v){this._text=v}, get textContent(){return this._text},
 set innerHTML(v){if(v==='')this.children=[]}, get innerHTML(){return ''},
 appendChild(c){this.children.push(c)}, addEventListener(){}};}
const tokenList=el(), walk=el();
global.document={hidden:scenario.hidden,
 getElementById:id=>id==='token-list'?tokenList:walk,
 querySelector:()=>({getAttribute:()=>'csrf'}),
 createElement:()=>el(), addEventListener(){}};
global.localStorage={getItem:()=>'5',setItem(){}};
global.setInterval=()=>{};
global.fetch=async(url)=>{fetches.push(url);
 const r=scenario.responses[url];
 return {ok:r.ok, json:async()=>r.body};};
eval(fs.readFileSync(process.argv[2],'utf8'));
setTimeout(()=>{
 const texts=[];
 (function walkEl(e){if(e._text)texts.push(e._text);(e.children||[]).forEach(walkEl)})(tokenList);
 console.log(JSON.stringify({fetches,texts}));
},80);
'''

def run(scenario):
    out = subprocess.run(['node','-e',HARNESS,'x',str(ROOT/'static/js/my-token.js'),json.dumps(scenario)],
                         capture_output=True,text=True,timeout=10)
    # node -e argv offset: argv[1]=x argv[2]=file argv[3]=json
    assert out.returncode==0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])

TOKEN=dict(id=15,number='P-015',service='Print Shop',priority='Normal',status='Waiting',
           pages=2,copies=1,colour='Black and White',price=4,recall_count=0,recalled=False,calledAt=None)
OLD=dict(TOKEN,id=5,number='P-005',price=None,pages=5)

class MyTokenRegression(unittest.TestCase):
    def scen(self,tokens,hidden=True,ok=True):
        return dict(hidden=hidden,responses={
            '/api/my-tokens':dict(ok=ok,body=dict(tokens=tokens) if ok else dict(error='x')),
            '/api/queue-board':dict(ok=True,body=dict(tokens=tokens))})
    def test_hidden_initial_load_with_tokens(self):  # root-cause regression
        r=run(self.scen([TOKEN],hidden=True))
        self.assertIn('/api/my-tokens',r['fetches'])
        self.assertIn('P-015',r['texts']); self.assertTrue(any('₹4' in t for t in r['texts']))
    def test_no_tokens(self):
        r=run(self.scen([])); self.assertIn('You have no tokens yet.',r['texts'])
    def test_old_null_price(self):
        r=run(self.scen([OLD])); self.assertIn('P-005',r['texts'])
        self.assertFalse(any('₹' in t for t in r['texts']))
    def test_api_error_unauth(self):
        r=run(self.scen([],ok=False)); self.assertIn('Unable to load your tokens.',r['texts'])
    def test_prepare_threshold_disabled(self):
        self.assertIn('"prepare_threshold": None',(ROOT/'database.py').read_text())

if __name__=='__main__': unittest.main()
