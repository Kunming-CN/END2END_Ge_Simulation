// Browser contract checks with a small DOM substitute; no scientific workers.
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
class Element {
  constructor(tag='div'){this.tagName=tag;this.children=[];this.parentElement=null;this.rootConnected=false;this.value='';this.checked=false;this.disabled=false;this._textContent='';this.textWrites=0;this.dataset={};this.style={};this.open=false;this.selectionStart=null;this.selectionEnd=null;this.selectionDirection=null;this.focusLosses=0;this.moves=0;}
  get isConnected(){return this.rootConnected||this.parentElement?.isConnected===true;}
  get ownerDocument(){return fixtureDocument;}
  get textContent(){return this._textContent;}
  set textContent(text){this.textWrites++;for(const n of [...this.children])this.removeChild(n);this._textContent=text;}
  contains(n){return n===this||this.children.some(child=>child.contains?.(n));}
  insertBefore(n,before){if(n.parentElement){n.moves++;n.parentElement.removeChild(n);}const index=before===null?this.children.length:this.children.indexOf(before);assert.ok(index>=0);this.children.splice(index,0,n);n.parentElement=this;return n;}
  removeChild(n){const index=this.children.indexOf(n);assert.ok(index>=0);if(this.isConnected&&n.contains?.(fixtureDocument.activeElement)){fixtureDocument.activeElement.focusLosses++;fixtureDocument.activeElement=fixtureDocument.body;}this.children.splice(index,1);n.parentElement=null;return n;}
  append(...nodes){for(const n of nodes)this.insertBefore(n,null);if(this.tagName==='select'&&this.children.length&&this.value==='')this.value=this.children[0].value;}
  replaceChildren(...nodes){for(const n of [...this.children])this.removeChild(n);this._textContent='';this.value='';this.append(...nodes);}
  addEventListener(name,fn){this['on'+name]=fn;}
  scrollIntoView(){}
  focus(){if(this.isConnected&&!this.disabled)fixtureDocument.activeElement=this;}
  setSelectionRange(start,end,direction='none'){this.selectionStart=start;this.selectionEnd=end;this.selectionDirection=direction;}
  click(){if(this.disabled)return;this.clicked=true;return this.onclick?.();}
  getContext(kind){assert.equal(this.tagName,'canvas');assert.equal(kind,'2d');return {
    createImageData:(width,height)=>({data:new Uint8ClampedArray(width*height*4)}),
    putImageData:image=>{this.pixels=Array.from(image.data);},beginPath(){},stroke(){},fillText(){},
    moveTo(x,y){assert.ok(Number.isFinite(x)&&Number.isFinite(y));},lineTo(x,y){assert.ok(Number.isFinite(x)&&Number.isFinite(y));}};}
  pressKey(key){if(fixtureDocument.activeElement!==this)return;if(this.tagName==='button'&&['Enter',' '].includes(key))return this.click();if(this.tagName==='summary'&&['Enter',' '].includes(key))this.parentElement.open=!this.parentElement.open;}
  setAttribute(name,value){this[name]=value;}
  removeAttribute(name){delete this[name];}
}
const svgNs='http://www.w3.org/2000/svg';
function xml(tag,attrs={},children=[]){return {nodeType:1,localName:tag,prefix:null,namespaceURI:null,attributes:Object.entries(attrs).map(([name,value])=>({name,value,prefix:null})),childNodes:children};}
const svgDocument={doctype:null,documentElement:xml('svg',{role:'img',viewBox:'0 0 600 205'},[xml('polyline',{points:'55,160 565,35',fill:'none',stroke:'currentColor','stroke-width':'1.7'}),xml('text',{x:'5',y:'35'},[{nodeType:3,nodeValue:'-0.003'}])]),getElementsByTagName:()=>[]};
class Parser{parseFromString(){return svgDocument;}}
const elements=new Map(),get=id=>{if(!elements.has(id)){const find=n=>n.id===id?n:n.children?.map(find).find(Boolean);for(const root of elements.values()){const found=find(root);if(found)return found;}const root=new Element(['cryostat','detector','source','pose','threads','event','group','gegi-event','gegi-channel','gegi-digital-strip','gegi-digital-neighbor','gegi-saved-campaign','gegi-saved-calibration','gegi-saved-job','gegi-dual-source-a','gegi-dual-source-b','gegi-dual-job'].includes(id)?'select':'div');root.rootConnected=true;elements.set(id,root);}return elements.get(id);};
const fixtureDocument={getElementById:get,createElement:tag=>new Element(tag),createElementNS:(ns,tag)=>{const n=new Element(tag);n.namespaceURI=ns;return n;},createTextNode:text=>({textContent:text}),querySelectorAll:selector=>{const match=/^\[data-([a-z-]+)\]$/.exec(selector);assert.ok(match,selector);const key=match[1].replace(/-([a-z])/g,(_,letter)=>letter.toUpperCase());return [...elements.values()].filter(element=>Object.hasOwn(element.dataset,key));}};
for(const match of fs.readFileSync(__dirname+'/local_workflow.html','utf8').matchAll(/<([a-z][a-z0-9-]*)\b([^>]*)>/gi)){const id=/\bid="([^"]+)"/.exec(match[2]);if(!id&&!/\bdata-/.test(match[2]))continue;const element=get(id?.[1]||'fixture-control-'+elements.size);element.tagName=match[1];for(const data of match[2].matchAll(/\bdata-([a-z-]+)="([^"]+)"/g))element.dataset[data[1].replace(/-([a-z])/g,(_,letter)=>letter.toUpperCase())]=data[2];if(/\bhidden(?:\s|$)/.test(match[2]))element.hidden=true;}
fixtureDocument.body=new Element('body');fixtureDocument.body.rootConnected=true;fixtureDocument.activeElement=fixtureDocument.body;
const startupFetches=[];
const context=vm.createContext({document:fixtureDocument,DOMParser:Parser,
  location:{hash:'#fixture',pathname:'/'},sessionStorage:{getItem:()=>'',setItem:()=>{}},history:{replaceState:()=>{}},
  URL:{createObjectURL:()=> 'blob:fixture',revokeObjectURL:()=>{}},URLSearchParams,TextDecoder,Uint8Array,confirm:()=>true,fetch:path=>{startupFetches.push(path);return path==='/api/workflow/setup'?Promise.resolve({ok:true,json:async()=>({platform:'windows',prerequisites:[{id:'fixture',label:'Startup test fixture',status:'unavailable',detail:'Mocked environment response.',action:'Recheck prerequisites.'}],checks:[]})}):new Promise(()=>{});},setInterval:()=>{},setTimeout:()=>{}});
vm.runInContext(fs.readFileSync(__dirname+'/focused_plots.js','utf8'),context);
vm.runInContext(fs.readFileSync(__dirname+'/local_workflow.js','utf8'),context);
assert.deepEqual(startupFetches,['/api/workflow/setup','/api/workflow/catalog']);
function run(code){return vm.runInContext(code,context);}
function descendants(n){return n.children.flatMap(child=>[child,...descendants(child)]);}
// Older contracts isolate optional availability traffic; changed-path tests restore the actual request.
run(`const originalResultOptionsRequest=resultOptionsRequest;resultOptionsRequest=async job=>({kind:'local_saved_result_options_v1',name:job.name,configuration_sha256:job.configuration_sha256,feature_export_present:false,acquisition_export_present:false,spectrum_file:null,spectrum_scope:null});`);
run(`catalog={electronics_keys:Object.keys(labels),electronics_defaults:{},sources:[{id:'mono_gamma_662_axis_v1',label:'Gamma',pose:'plus5mm',pose_label:'+5 mm along global y',counts:[20],fixed_seed:26092631,details:'One 662 keV gamma per primary; fixed global −y beam, time zero.',count_unit:'initial gamma primaries'},{id:'cs137_point_decay_v1',label:'Cs137',pose:'nominal',pose_label:'Nominal source anchor',counts:[20,500],details:'One initial Cs137 decay per primary; isolated pulse windows retain daughter timing.',count_unit:'initial Cs137 decays',fixed_seed:null}],cryostats:[{id:'lbnl_modular_nominal_v1',available:true}],detectors:[{id:'AK02',available:true,sources:['mono_gamma_662_axis_v1','cs137_point_decay_v1']},{id:'SAP22',available:true,sources:['mono_gamma_662_axis_v1','cs137_point_decay_v1']},{id:'GeRC02',available:true,sources:['cs137_point_decay_v1'],operating_label:'Li50min +240 V'},{id:'KMRC01_candidate',available:true,sources:['cs137_point_decay_v1'],operating_label:'−370 V; fixed −1 wiring'}]};`);
run(`catalog.sources.find(s=>s.id==='cs137_point_decay_v1').source_angle={enabled:true,min_deg:-30,max_deg:30,version:'source_capsule_angular_pose_v1',convention:'Degrees from global +y toward +x around global z at x=0,y=1.473 mm; engineering placement'};
const sourcePose30={kind:'source_capsule_angular_pose_v1',schema_version:1,angle_deg:30,position_global_mm:[17.8,32.303504374726016,.290],capsule_rotation_local_to_global:[[.8660254037844387,0,.5],[-.5,0,.8660254037844387],[0,-1,0]],capsule_axis_global:[.5,.8660254037844387,0],coordinate_convention:'Degrees from global +y toward +x around global z at x=0,y=1.473 mm; engineering placement',anchors_sha256:'8'.repeat(64)};`);
get('source').value='cs137_point_decay_v1';run('angleFields()');
assert.match(get('angle-limit').textContent,/Nonzero-angle Run is unavailable/);
run("catalog.sources.find(s=>s.id==='cs137_point_decay_v1').source_angle.nonzero_execution_ready=true;angleFields()");
assert.match(get('angle-limit').textContent,/Supported source angle:.*Run uses the checked pose/);
assert.doesNotMatch(get('angle-limit').textContent,/Run is unavailable/);
run("catalog.sources.find(s=>s.id==='cs137_point_decay_v1').source_angle.nonzero_execution_ready=false");
// A primary's delayed groups and zero primaries are all independently selectable.
run(`result={job:{name:'fixture'},records:[
 {record_kind:'decay',event_id:7,deposited_energy_keV:4,pulse_count:2,zero_deposit:false},
 {record_kind:'pulse',event_id:7,group_id:0,origin_time_ns:10,deposited_energy_keV:1,final_induced_keV:-0.003,readout:{reconstructed_energy_keV:null}},
 {record_kind:'pulse',event_id:7,group_id:1,origin_time_ns:500000,deposited_energy_keV:3,final_induced_keV:1e-12,readout:{reconstructed_energy_keV:2.5}},
 {record_kind:'decay',event_id:8,deposited_energy_keV:0,pulse_count:0,zero_deposit:true}],traces:[]};$('event').value='7';showEvent();`);
assert.equal(get('group').children.length,3);
get('group').value='1';run('showGroup()');
assert.match(get('event-identity').textContent,/primary 7 · pulse group 0 · origin 10 ns/);
assert.match(get('analysis-selection').textContent,/Saved run fixture.*initial primary ID 7.*local initial ID 7.*pulse group 0.*origin 10 ns/);
assert.match(get('analysis-filter').textContent,/Raw LH5: filter evtid = 7.*Derived JSONL\/CSV: filter event_id = 7.*rows that carry group_id, filter group_id = 0/);
assert.equal(get('result-data').children[0].children[1].children[0].textContent,'-0.003');
get('group').value='2';run('showGroup()');
assert.match(get('analysis-filter').textContent,/group_id = 1/);
assert.equal(get('result-data').children[0].children[1].children[0].textContent,'1e-12');
assert.equal(get('result-data').children[0].children[2].children[0].textContent,'2.5');
assert.match(get('event-record').textContent,/500000/);
get('event').value='8';run('showEvent()');
assert.equal(get('group').children.length,1);
assert.equal(get('result-data').children[0].children[0].children[0].textContent,'0');
assert.equal(get('result-data').children[0].children[1].children[0].textContent,'0');
assert.match(get('analysis-filter').textContent,/evtid = 8.*group_id is null/);
assert.match(get('analysis-state').textContent,/Zero deposition.*no pulse group.*No deposition waveform or reconstructed energy is inferred/);
get('event').value='999';run('showEvent()');
assert.equal(get('event-identity').textContent,'');assert.equal(get('result-data').children.length,0);
assert.match(get('analysis-selection').textContent,/no primary selected/);assert.doesNotMatch(get('analysis-filter').textContent,/evtid = 8/);
// Initial presentation finds saved native-completed pulses even with negative
// KM charge. No primary/zero/failure is removed from the actual selector.
run(`const ringRows=[{record_kind:'decay',event_id:0,deposited_energy_keV:0,pulse_count:0,zero_deposit:true},
 {record_kind:'pulse',event_id:1,group_id:0,deposited_energy_keV:4,status:'native_transport_failed',readout:null},
 {record_kind:'decay',event_id:2,deposited_energy_keV:4,pulse_count:1},
 {record_kind:'pulse',event_id:2,group_id:0,deposited_energy_keV:4,final_induced_keV:-3.9,readout:{reconstructed_energy_keV:4}}];`);
assert.deepEqual(JSON.parse(run("JSON.stringify(firstSavedWaveform(ringRows,[{event_id:2,group_id:0}]))")),{id:2,groupIndex:1});
assert.equal(run('firstSavedWaveform(ringRows,[])'),null);
// Primary hints describe loaded records without filtering, sorting, inventing
// zeros, or equating a scalar group count/readout acceptance with a waveform.
run(`const hintRows=[
 {record_kind:'decay',event_id:12,pulse_count:0,zero_deposit:true,deposited_energy_keV:0},
 {record_kind:'decay',event_id:5,pulse_count:1,deposited_energy_keV:4},
 {record_kind:'pulse',event_id:5,group_id:0,deposited_energy_keV:4,final_induced_keV:-3.9,readout:{accepted:true,reconstructed_energy_keV:4}},
 {record_kind:'pulse',event_id:7,group_id:0,deposited_energy_keV:4,status:'native_transport_failed',native_error:{exact_error:'retained'},final_induced_keV:null,accepted:false,readout:null},
 {initial_primary_id:2,event_id:91,zero_ge:true,truth_ge_edep_keV:0,readout:{accepted:false,rejection_reason:'below_threshold',trace:{}}},
 {initial_primary_id:9,event_id:92,zero_ge:false,truth_ge_edep_keV:4,status:'native_completed',readout:{accepted:false,rejection_reason:'below_threshold'}},
 {record_kind:'pulse',event_id:20,group_id:0,deposited_energy_keV:4,readout:{accepted:false,rejection_reason:'saturated',saturated:true}},
 {record_kind:'decay',event_id:14,pulse_count:2,deposited_energy_keV:4},
 {record_kind:'pulse',event_id:14,group_id:0,deposited_energy_keV:2,readout:{accepted:true}},
 {record_kind:'pulse',event_id:14,group_id:1,deposited_energy_keV:2,readout:{accepted:false,rejection_reason:'negative_input'}},
 {event_id:31,truth_ge_edep_keV:null,trace_saved:true,final_induced_keV:null,readout:null},
 {record_kind:'decay',event_id:32,pulse_count:3,deposited_energy_keV:4},
 {record_kind:'decay',event_id:33,pulse_count:0,deposited_energy_keV:0},
 {record_kind:'pulse',event_id:34,group_id:0,deposited_energy_keV:4,readout:{reconstructed_energy_keV:null}},
 {record_kind:'pulse',event_id:35,group_id:0,deposited_energy_keV:2,status:'native_failed',readout:null},
 {record_kind:'pulse',event_id:35,group_id:1,deposited_energy_keV:2,readout:{accepted:true}},
 {record_kind:'pulse',event_id:36,group_id:0,deposited_energy_keV:2,readout:{accepted:true}},
 {record_kind:'pulse',event_id:36,group_id:1,deposited_energy_keV:2,readout:{accepted:false,saturated:true}},
 {record_kind:'pulse',event_id:37,group_id:0,deposited_energy_keV:2,readout:{accepted:true}},
 {record_kind:'pulse',event_id:37,group_id:1,deposited_energy_keV:2,readout:null},
 {event_id:38,truth_ge_edep_keV:4,readout:{accepted:true,trace:{}},trace_saved:true},
 {record_kind:'pulse',event_id:39,group_id:0,deposited_energy_keV:4,readout:null}
];const hintTraces=[{event_id:5,group_id:0},{initial_primary_id:32,group_id:0}];
const hintBefore=JSON.stringify([hintRows,hintTraces]);const hintIds=[...new Set(hintRows.map(recordPrimary))];
const hintOptions=primaryOptions(hintIds,hintRows,hintTraces);options('event',hintOptions);`);
assert.deepEqual(get('event').children.map(o=>o.value),['12','5','7','2','9','20','14','31','32','33','34','35','36','37','38','39']);
assert.equal(get('event').children.length,run('hintIds.length'));
assert.ok(get('event').children.every(o=>o.disabled===false));
const hintLabels=new Map(get('event').children.map(o=>[o.value,o.textContent]));
for(const [id,label]of Object.entries({12:'zero deposition',5:'1 group · readout accepted · waveform saved',7:'1 group · native failure',2:'known zero input · readout rejected',9:'1 group · readout rejected',20:'1 group · readout saturated',14:'2 groups · mixed readout',31:'pulse status unknown · readout unavailable',32:'3 reported groups',33:'0 reported groups',34:'1 group · readout status unknown',35:'2 groups · mixed; native failure',36:'2 groups · mixed readout; saturation',37:'2 groups · readout partly unavailable',38:'pulse status unknown · readout accepted',39:'1 group · readout unavailable'}))assert.equal(hintLabels.get(id),id+' · '+label);
assert.equal(run('JSON.stringify([hintRows,hintTraces])'),run('hintBefore'));
assert.deepEqual(JSON.parse(run('JSON.stringify(firstSavedWaveform(hintRows,hintTraces))')),{id:5,groupIndex:1});
assert.equal(run('primaryHint(primaryRecords(hintRows,5),[])'),'1 group · readout accepted');
assert.equal(run("primaryHint([{initial_primary_id:40,zero_ge:false,truth_ge_edep_keV:4,status:'native_failed',readout:null}],[])"),'1 group · native failure');
assert.doesNotMatch(hintLabels.get('31')+hintLabels.get('32')+hintLabels.get('33')+hintLabels.get('38'),/waveform saved|zero deposition|known zero input/);
// Every selected field and both gate boundaries are part of the checked data.
run('electronics();');
for(const label of get('electronics').children)assert.equal(label.htmlFor,label.children[0].id);
const html=fs.readFileSync(__dirname+'/local_workflow.html','utf8').replace(/\s+/g,' ');
assert.match(html,/position_mm in mm and global_position_m in m/);
assert.match(html,/raw LH5, position columns use m, step edep uses keV and time uses ns; track and particle ekin use MeV/);
assert.match(html,/raw_tables.*columns; those units are authoritative/);
assert.match(html,/Deposition time, particle creation time and carrier drift time describe different stages/);
assert.doesNotMatch(html,/Energy uses keV; positions use mm/);
for(const page of ['new','runs','help'])assert.match(html,new RegExp('data-page="'+page+'"'));assert.match(html,/id="start"[^>]*>Start simulation/);
assert.match(html,/id="standard-task"/);
assert.match(html,/id="run-detail"[^>]*hidden/);
assert.match(html,/id="pipeline"/);
assert.match(html,/Selected saved-run settings · exact recorded inputs/);
assert.match(html,/id="start"[^>]+aria-describedby="run-readiness"/);
assert.match(html,/id="run-readiness"[^>]+role="status"[^>]+aria-live="polite"/);
assert.match(html,/<details id="legacy-recovery" hidden>/);
for(const id of ['cryostat','detector','source','pose','angle-deg','count','threads','seed','name','use-peak-gate','event','group'])assert.match(html,new RegExp('<label for="'+id+'"'));
assert.match(html,/id="angle-deg" type="number" min="-30" max="30" step="any" value="0"/);
for(const [id,value]of Object.entries({name:'fixture',cryostat:'lbnl_modular_nominal_v1',detector:'AK02',source:'mono_gamma_662_axis_v1',pose:'plus5mm','angle-deg':'0',count:'20',seed:'26092631',threads:'2'}))get(id).value=value;
for(const key of run('Object.keys(labels)'))get('setting-'+key).value=key==='peak_policy'?'signed_input_positive_peak':key.startsWith('peak_gate_')?'':1;
get('setting-peak_gate_start_ns').value='100';get('setting-peak_gate_end_ns').value='2000';
assert.equal(run('config().electronics.peak_gate_start_ns'),null);
get('use-peak-gate').checked=true;run('gateFields();');
assert.equal(run('config().electronics.peak_gate_start_ns'),100);
assert.equal(run('config().electronics.peak_gate_end_ns'),2000);
run("checked={check_id:'old'};invalidate();");assert.equal(run('checked'),null);assert.equal(get('start').disabled,false);
assert.equal(run('importedConfig(config()).seed'),26092631);
assert.throws(()=>run('importedConfig({...config(),seed:42})'),/unavailable/);
assert.throws(()=>run('importedConfig({...config(),extra:1})'),/fields/);
// Zero-angle export retains the exact legacy selection shape; only admitted
// decay sources can import or submit a bounded nonzero angle.
assert.equal(run("Object.hasOwn(config(),'angle_deg')"),false);
assert.equal(run("Object.hasOwn(importedConfig({...config(),angle_deg:0}),'angle_deg')"),false);
for(const bad of [true,'30',null,30,-30])assert.throws(()=>run(`importedConfig({...config(),angle_deg:${JSON.stringify(bad)}})`),/angle/);
get('source').value='cs137_point_decay_v1';run('sourceChanged();');
assert.equal(get('angle-deg').disabled,false);assert.match(get('angle-limit').textContent,/-30° to 30°.*engineering placement/);
assert.equal(get('angle-deg').value,'0');assert.equal(run("Object.hasOwn(config(),'angle_deg')"),false);
for(const angle of [30,-30]){get('angle-deg').value=String(angle);run('invalidate();');assert.equal(run('config().angle_deg'),angle);assert.equal(run('importedRequest(batchRequest(config())).angle_deg'),angle);assert.equal(get('start').disabled,false);}
for(const bad of [true,'30',null,30.0001,-30.0001])assert.throws(()=>run(`importedRequest(batchRequest({...config(),angle_deg:${JSON.stringify(bad)}}))`),/angle/);
for(const bad of ['NaN','Infinity','-Infinity'])assert.throws(()=>run(`importedRequest(batchRequest({...config(),angle_deg:${bad}}))`),/angle/);
for(const bad of ['', 'NaN','31','-31']){get('angle-deg').value=bad;assert.throws(()=>run('config()'),/angle/);}
get('angle-deg').value='30';run('invalidate();');assert.match(get('source-pose-preview').textContent,/Start simulation checks/);
run('showPose({selection:config(),source_pose:sourcePose30,source_position_global_mm:sourcePose30.position_global_mm});');
assert.match(get('source-pose-preview').textContent,/Checked effective source pose · angle 30°.*capsule axis/);
assert.ok(get('source-pose-preview').textContent.includes(run('sourcePose30.position_global_mm.join(", ")')));
assert.deepEqual(JSON.parse(get('source-pose-identity').textContent).source_pose,JSON.parse(run('JSON.stringify(sourcePose30)')));
assert.equal(JSON.parse(get('source-pose-identity').textContent).source_pose.anchors_sha256,'8'.repeat(64));
get('angle-deg').value='-30';run('invalidate();');assert.match(get('source-pose-preview').textContent,/Start simulation checks/);assert.equal(get('source-pose-identity').textContent,'No checked source pose.');
get('source').value='mono_gamma_662_axis_v1';run('sourceChanged();');assert.equal(get('angle-deg').value,'0');assert.equal(get('angle-deg').disabled,true);assert.equal(run("Object.hasOwn(config(),'angle_deg')"),false);
assert.equal(get('count').value,'20');assert.equal(get('seed').value,'26092631');
// Ring changes visibly remove unavailable gamma; imports cannot bypass this.
get('detector').value='KMRC01_candidate';run('detectorChanged();');
assert.equal(get('source').children.length,1);assert.equal(get('source').value,'cs137_point_decay_v1');
assert.match(get('operating-details').textContent,/−370 V; fixed −1 wiring/);
assert.throws(()=>run("importedConfig({...config(),source:'mono_gamma_662_axis_v1',pose:'plus5mm'})"),/unavailable/);
get('detector').value='GeRC02';run('detectorChanged();');assert.match(get('operating-details').textContent,/Li50min/);
get('detector').value='AK02';run('detectorChanged();');get('source').value='mono_gamma_662_axis_v1';run('sourceChanged();');
assert.equal(get('source').children.length,2);
assert.match(html.replace(/\s+/g,''),/\.plot\{margin:0;min-width:0;?\}/);assert.match(html.replace(/\s+/g,''),/\.plot-grid>p,\.plot-grid>small\{grid-column:1\/-1;min-width:0;overflow-wrap:anywhere;?\}/);
// Every catalog model is selectable for inspection, while unsupported selections
// cannot Check, Start or export. The immutable selected run stays independent.
run("const currentModels=catalog.detectors;catalog.detectors=[...currentModels,...Array.from({length:13},(_,i)=>({id:'view-'+i,label:'Reference '+i,available:false,reason:'No checked connector',sources:[],model:{group:'reference',status:'reference only',assumptions:['No physical identity claim'],contacts:[{id:1,name:'readout',potential_V:0},{id:2,name:'outer',potential_V:-380}],readout_contact_id:1},geometry_url:'https://example.test/geometry'}))];options('detector',catalog.detectors,true);");
assert.equal(get('detector').children.length,17);
assert.ok(get('detector').children.every(n=>!n.disabled));
for(let i=0;i<13;i++){
  get('detector').value='view-'+i;run('detectorChanged();');
  assert.equal(get('source').children.length,0);assert.equal(get('count').children.length,0);
  assert.match(get('model-capability').textContent,/View only.*No checked connector/);
  assert.match(get('setup-preview').textContent,/view only; no source/);
  assert.equal(get('model-contacts').children[1].textContent,'Contact 2 · outer · -380 V');
  for(const id of ['check','start','save','source','count'])assert.equal(get(id).disabled,true,id);
  assert.equal(get('load').disabled,false);
  assert.throws(()=>run('importedConfig({...config(),source:"cs137_point_decay_v1",pose:"nominal",primary_count:20})'),/unavailable/);
}
run("catalog.detectors.push({id:'GeGI_3D',available:false,sources:[],model:{contacts:Array.from({length:34},(_,i)=>({id:i+1,name:'strip '+(i+1),potential_V:i<17?-879:0})),readout_contact_id:9}});");get('detector').value='GeGI_3D';run('detectorChanged();');
assert.equal(get('model-contacts').children.length,34);assert.equal(get('model-contact-list').open,false);assert.match(get('model-contact-summary').textContent,/34 contacts.*readout contact 9/);
assert.equal(get('model-contacts').children[8].textContent,'Contact 9 · strip 9 · -879 V · catalog readout');
run('catalog.detectors=currentModels;');get('detector').value='AK02';run('detectorChanged();');
// The common model entry is selected by its checked contract, not detector IDs.
get('browse-catalog').checked=true;
run("catalog.detectors.push({id:'AK01',available:true,workflow_kind:'local_catalog_workflow_v1',sources:['cs137_point_decay_v1'],operating_label:'Original 78 K; readout contact 1; contact 2 +700 V',parameter_summary:[{label:'Model temperature',value:78,unit:'K'},{label:'Readout contact',value:1}],checks:[{label:'Cryostat fit',status:'supported',detail:'Fits the selected LBNL cavity'}]},{id:'large-model',available:false,block_code:'cryostat_size',reason:'Radius 40 mm exceeds cryostat half-width 20.574 mm; a larger cryostat is needed.',sources:[],operating_label:'Original 92.3 K; readout contact 9'});options('detector',detectorItems(),true);");
assert.ok(get('detector').children.slice(0,5).every(n=>!n.textContent.includes('larger cryostat')));
get('detector').value='AK01';run('detectorChanged();');
assert.equal(run('sharedModelSelection()'),true);assert.equal(get('check').disabled,false);
assert.match(get('model-capability').textContent,/Ready for simulation in this cryostat/);
assert.equal(get('model-parameters').children[0].textContent,'Model temperature: 78 K');
assert.equal(get('model-parameters').children[1].textContent,'Readout contact: 1');
get('detector').value='large-model';run('detectorChanged();');
assert.match(get('model-capability').textContent,/Radius 40 mm.*20.574 mm.*larger cryostat/);
assert.doesNotMatch(get('model-capability').textContent,/pending|missing input/i);
assert.equal(get('check').disabled,true);assert.equal(get('model-parameters').children[0].textContent,'Original 92.3 K; readout contact 9');
assert.ok(get('detector').children.find(n=>n.value==='large-model').textContent.endsWith('Needs larger cryostat'));
get('detector').value='AK02';run('detectorChanged();');
// Open logs stay outside the recreated run cards; Results has an observed label.
get('log-text').textContent='retained UTF-16 diagnostic';get('log-view').hidden=false;
run("renderJobs({busy:false,jobs:[]});renderJobs({busy:false,jobs:[]});stageList({results:{status:'completed',elapsed_seconds:0.01}});");
assert.equal(get('log-text').textContent,'retained UTF-16 diagnostic');assert.equal(get('log-view').hidden,false);
assert.match(get('pipeline').children[4].children[1].children[0].textContent,/0.01 s observed/);
run("stageList({geometry:{status:'completed',reuse:'verified_transport_prefix',original_elapsed_seconds:7.62}});");
assert.match(get('pipeline').children[0].children[1].children[0].textContent,/Reused · originally 7.62 s/);
run("stageList({event_ledger:{status:'completed',reuse:'verified_transport_prefix',original_elapsed_seconds:null,elapsed_seconds:null,exit_code:null,finished_utc:null}});");
assert.match(get('pipeline').children[2].children[1].children[0].textContent,/saved artifacts verified; original execution time unavailable/);
assert.doesNotMatch(get('pipeline').children[2].children[1].children[0].textContent,/0\.00 s/);
run("continuationNames.set('m14a-gamma-ui-02','chosen-new-name');renderJobs({busy:true,jobs:[{id:'a',name:'m14a-gamma-ui-02',status:'dispatch_uncertain',can_continue_prefix:true,selection:{detector:'SAP22',source:'mono_gamma_662_axis_v1',primary_count:20},stages:{}}]});");
const continuation=get('run-detail-content').children[0].children.find(n=>n.tagName==='label');
assert.equal(continuation.htmlFor,'continue-name-a');assert.equal(continuation.children[0].value,'chosen-new-name');
assert.ok(get('run-detail-content').children[0].children.some(n=>n.textContent==='Continue from verified transport'));
run("renderJobs({busy:true,jobs:[{id:'b',name:'ring-ended',status:'dispatch_uncertain',can_finalize_results:true,selection:{detector:'GeRC02',source:'cs137_point_decay_v1',primary_count:500},stages:{}}]});");
assert.ok(get('run-detail-content').children[0].children.some(n=>n.textContent==='Finalize saved results'));
assert.ok(get('run-detail-content').children[0].children.some(n=>/No simulation is repeated/.test(n.textContent)));
assert.match(fs.readFileSync(__dirname+'/local_workflow.js','utf8'),/api\('\/api\/workflow\/finalize-results',\{name:job.name\}\)/);
run("renderJobs({busy:true,jobs:[{id:'b',name:'ring-ended',status:'dispatch_uncertain',can_finalize_results:false,selection:{detector:'GeRC02',source:'cs137_point_decay_v1',primary_count:500},stages:{}}]});");
assert.ok(!get('run-detail-content').children[0].children.some(n=>n.textContent==='Finalize saved results'));
run('renderJobs({busy:false,jobs:[]});');
// The read-only saved completion action remains visible beside uncertain work.
run("const launchFailure={id:'not-created',name:'not-created',status:'dispatch_uncertain',execution_contract:'serial_batches_v3',can_inspect_failure:false,can_recover_launch:true,error:'Original preparation error',selection:{detector:'AK02',source:'cs137_point_decay_v1',primary_count:500},stages:{}};renderJobs({busy:true,jobs:[launchFailure]});");
assert.ok(get('run-detail-content').children[0].children.some(n=>n.textContent==='Recover not-launched failure'));
assert.ok(!get('run-detail-content').children[0].children.some(n=>n.textContent==='Verify existing completion'||n.textContent==='Inspect denied launch'));
assert.ok(get('run-detail-content').children[0].children.some(n=>/process creation was never invoked/.test(n.textContent)));
assert.ok(get('run-detail-content').children[0].children.some(n=>n.textContent==='Original preparation error'));
run("renderJobs({busy:true,jobs:[{...launchFailure,can_recover_launch:false}]});");
assert.ok(!get('run-detail-content').children[0].children.some(n=>n.textContent==='Recover not-launched failure'));
assert.ok(get('run-detail-content').children[0].children.some(n=>n.textContent==='Verify existing completion'));
run("renderJobs({busy:false,jobs:[{...launchFailure,status:'launch_failed',can_recover_launch:false}]});");
assert.ok(get('run-detail-content').children[0].children.some(n=>/No calculation started.*new run name/.test(n.textContent)));
assert.ok(!get('run-detail-content').children[0].children.some(n=>n.textContent==='Resume saved settings'||n.textContent==='Recover not-launched failure'));
assert.match(fs.readFileSync(__dirname+'/local_workflow.js','utf8'),/api\('\/api\/workflow\/recover-launch',\{name:job.name\}\)/);
run("renderJobs({busy:true,jobs:[{...launchFailure,status:'stopped',can_recover_launch:false,can_verify_saved_execution:true}]});");
assert.ok(get('run-detail-content').children[0].children.some(n=>n.textContent==='Verify saved execution'));
assert.ok(get('run-detail-content').children[0].children.some(n=>/CLI Resume.*new sealed boundary/.test(n.textContent)));
assert.ok(get('run-detail-content').children[0].children.some(n=>n.textContent==='Resume saved settings'));
run("renderJobs({busy:false,jobs:[{...launchFailure,status:'launch_failed',can_recover_launch:false,can_verify_saved_execution:false}]});");
assert.ok(!get('run-detail-content').children[0].children.some(n=>n.textContent==='Verify saved execution'));
run('renderJobs({busy:false,jobs:[]});');
run("renderJobs({busy:true,jobs:[]});renderLegacy({gamma:{busy:true,jobs:[{id:'old',label:'old-completion',status:'verification-required',blocks_new_work:true,can_verify:true}]}});");
assert.ok(get('legacy-runs').children[0].children.some(n=>n.textContent==='Verify saved completion'));
assert.match(get('legacy-notice').textContent,/Before starting another calculation.*Verify saved completion/);
assert.equal(get('legacy-recovery').open,false);
run("renderLegacy({gamma:{jobs:[{label:'held',status:'verification-required',blocks_new_work:true,can_verify:false}]}});");
assert.match(get('legacy-notice').textContent,/currently unavailable/);
assert.ok(!get('legacy-runs').children[0].children.some(n=>n.tagName==='button'));
run("renderLegacy({gamma:{jobs:[{label:'uncertain',status:'blocked',blocks_new_work:true,can_verify:false,error:{message:'Unknown worker lifetime'}}]}});");
assert.match(get('legacy-notice').textContent,/needs verification or inspection/);
assert.equal(get('legacy-notice').hidden,false);
run("renderLegacy({gamma:{jobs:[{label:'old-ended-failure',status:'failed',blocks_new_work:false,can_verify:false,error:{message:'Historical failure retained'}},{label:'verified',status:'completed',blocks_new_work:false,can_verify:true}]}});");
assert.equal(get('legacy-notice').hidden,true);
assert.ok(get('legacy-runs').children[0].children.some(n=>n.textContent==='Historical failure retained'));
assert.ok(!get('legacy-runs').children[0].children.some(n=>/stays unavailable/.test(n.textContent)));
run("renderLegacy({gamma:{jobs:[{label:'uncertain-failed',status:'failed',blocks_new_work:true,can_verify:false}]}});");
assert.equal(get('legacy-notice').hidden,false);
assert.match(get('legacy-notice').textContent,/needs verification or inspection/);
run("renderLegacy({gamma:{jobs:[]}});");assert.equal(get('legacy-notice').hidden,true);
get('legacy-recovery').open=true;
run("renderLegacy({gamma:{jobs:[]}});");assert.equal(get('legacy-recovery').open,false);assert.equal(get('legacy-recovery').hidden,true);
run('renderJobs({busy:false,jobs:[]});');
// STRICT-03: surviving controls retain actual node identity, keyboard focus,
// typed continuation text/caret and opened details through unchanged polls and
// meaningful updates. This substitute models removal/reinsertion focus loss;
// actual browser keyboard/timer acceptance is recorded separately.
run(`const focusJob={id:'focus-a',name:'focus-a',configuration_sha256:'9'.repeat(64),status:'stopped',can_continue_prefix:true,can_verify_saved_execution:true,selection:{detector:'AK02',source:'cs137_point_decay_v1',primary_count:500},stages:{geometry:{status:'completed',elapsed_seconds:1}}};
const otherFocusJob={...focusJob,id:'focus-b',name:'focus-b',configuration_sha256:'8'.repeat(64),can_continue_prefix:false};
const focusState={busy:false,jobs:[otherFocusJob,focusJob]};renderJobs(focusState);`);
const findButton=(card,label)=>card.children.find(n=>n.tagName==='button'&&n.textContent===label);
const focusedCard=get('run-detail-content').children[0],stagesButton=findButton(focusedCard,'View stages');
stagesButton.focus();const unchangedMoves=stagesButton.moves;
for(let i=0;i<2;i++){
  run('renderJobs(JSON.parse(JSON.stringify(focusState)));');
  assert.equal(get('run-detail-content').children[0],focusedCard);assert.equal(findButton(focusedCard,'View stages'),stagesButton);
  assert.equal(fixtureDocument.activeElement,stagesButton);assert.equal(stagesButton.moves,unchangedMoves);assert.equal(stagesButton.focusLosses,0);
}
const stageDetails=focusedCard.children.find(n=>n.tagName==='details'),stageSummary=stageDetails.children[0];
stageSummary.focus();stageSummary.pressKey(' ');assert.equal(stageDetails.open,true);
run('renderJobs({...focusState,jobs:[otherFocusJob,{...focusJob,error:"new diagnostic",stages:{geometry:{status:"completed",elapsed_seconds:2}}}]});');
assert.equal(fixtureDocument.activeElement,stageSummary);assert.equal(stageDetails.open,true);
assert.equal(stageDetails.children[0],stageSummary);assert.match(stageDetails.children.at(-1).textContent,/"elapsed_seconds": 2/);
const continuationInput=focusedCard.children.find(n=>n.tagName==='label').children[0];
continuationInput.value='typed-new-run';continuationInput.oninput();continuationInput.focus();continuationInput.setSelectionRange(2,8,'backward');
run('renderJobs({...focusState,busy:true,jobs:[otherFocusJob,{...focusJob,status:"dispatch_uncertain",can_recover_launch:true,error:"preparation failure"}]});');
assert.equal(fixtureDocument.activeElement,continuationInput);assert.equal(continuationInput.value,'typed-new-run');
assert.deepEqual([continuationInput.selectionStart,continuationInput.selectionEnd,continuationInput.selectionDirection],[2,8,'backward']);
assert.equal(get('continue-name-focus-a'),continuationInput);assert.equal(get('start').disabled,true);assert.equal(get('check').disabled,true);
assert.ok(findButton(focusedCard,'Recover not-launched failure'));assert.equal(findButton(focusedCard,'Resume saved settings'),undefined);
// A list reorder must restore the same surviving input if moving its card
// detaches focus. Removing an unavailable action must not focus another action.
run('renderJobs({...focusState,jobs:[focusJob,otherFocusJob]});renderJobs(focusState);');
assert.equal(get('run-detail-content').children[0],focusedCard);assert.equal(fixtureDocument.activeElement,continuationInput);
assert.deepEqual([continuationInput.selectionStart,continuationInput.selectionEnd,continuationInput.selectionDirection],[2,8,'backward']);
const removedResume=findButton(focusedCard,'Resume saved settings');removedResume.focus();
run('renderJobs({...focusState,busy:true,jobs:[otherFocusJob,{...focusJob,status:"running"}]});');
assert.equal(removedResume.isConnected,false);assert.equal(fixtureDocument.activeElement,fixtureDocument.body);
assert.ok(findButton(focusedCard,'Stop after current stage'));assert.equal(findButton(focusedCard,'Resume saved settings'),undefined);
// Polled status/receipt changes never switch the selected saved primary/group
// or manufacture values for a signed response with unavailable readout.
run(`showRun(focusJob);result={job:focusJob,records:[{record_kind:'decay',event_id:7,deposited_energy_keV:4,pulse_count:1},{record_kind:'pulse',event_id:7,group_id:3,origin_time_ns:5000,deposited_energy_keV:4,final_induced_keV:-4,readout:null}],traces:[]};$('event').value='7';showEvent(1);`);
const selectedFocusResult=run('result'),focusRecord=get('event-record').textContent;
get('event').focus();
run('renderJobs({...focusState,jobs:[otherFocusJob,{...focusJob,stages:{geometry:{status:"completed",elapsed_seconds:3}}}]});renderLegacy({gamma:{jobs:[]}});');
assert.equal(run('selectedJob'),'focus-a');assert.equal(run('result'),selectedFocusResult);
assert.equal(get('event').value,'7');assert.equal(get('group').value,'1');assert.equal(get('event-record').textContent,focusRecord);
assert.equal(fixtureDocument.activeElement,get('event'));assert.equal(get('result-data').children[0].children[1].children[0].textContent,'-4');
assert.equal(get('result-data').children[0].children[2].children[0].textContent,'Unavailable');
run("const legacyFocusState={gamma:{jobs:[{id:'legacy-focus',label:'legacy-focus',status:'verification-required',blocks_new_work:true,can_verify:true}]}};renderLegacy(legacyFocusState);");
const legacyCard=get('legacy-runs').children[0],legacyVerify=findButton(legacyCard,'Verify saved completion');legacyVerify.focus();
for(let i=0;i<2;i++){run('renderLegacy(JSON.parse(JSON.stringify(legacyFocusState)));');assert.equal(get('legacy-runs').children[0],legacyCard);assert.equal(findButton(legacyCard,'Verify saved completion'),legacyVerify);assert.equal(fixtureDocument.activeElement,legacyVerify);assert.equal(legacyVerify.moves,0);}
run('renderLegacy({gamma:{jobs:[{...legacyFocusState.gamma.jobs[0],label:"updated display label",error:{message:"new saved diagnostic"}}]}});');
assert.equal(fixtureDocument.activeElement,legacyVerify);assert.equal(findButton(legacyCard,'Verify saved completion'),legacyVerify);
assert.equal(legacyCard.children[0].textContent,'Saved gamma · updated display label');
run('renderLegacy({gamma:{jobs:[{...legacyFocusState.gamma.jobs[0],can_verify:false}]}});');
assert.equal(legacyVerify.isConnected,false);assert.equal(fixtureDocument.activeElement,fixtureDocument.body);
run('renderLegacy({gamma:{jobs:[]}});renderJobs({busy:false,jobs:[]});');
console.log('STRICT-03 unchanged renders, meaningful updates, reorder, focus/caret, details, current permission and saved primary/group contracts passed.');
// Editing the next setup never relabels the immutable run whose stages are shown.
run("const savedJob={name:'saved-sap-gamma',configuration_sha256:'a'.repeat(64),selection:{detector:'SAP22',source:'mono_gamma_662_axis_v1',primary_count:20,electronics:{gain:21}},stages:{geometry:{status:'completed',elapsed_seconds:7.62}}};showRun(savedJob);");
assert.match(get('saved-source-pose').textContent,/Selected run source pose · 662 keV · legacy source anchor/);
run("const angledJob={...savedJob,name:'saved-sap-angle',configuration_sha256:'7'.repeat(64),selection:{...savedJob.selection,source:'cs137_point_decay_v1',angle_deg:30},source_pose:sourcePose30,source_position_global_mm:sourcePose30.position_global_mm};showRun(angledJob);");
const immutablePose=get('saved-source-pose').textContent,immutablePlan=get('run-plan').textContent;
assert.match(immutablePose,/angle 30°.*17.8/);assert.equal(JSON.parse(immutablePlan).source_pose.anchors_sha256,'8'.repeat(64));
get('source').value='cs137_point_decay_v1';run('sourceChanged();');get('angle-deg').value='-30';run('invalidate();');
assert.equal(get('saved-source-pose').textContent,immutablePose);assert.equal(get('run-plan').textContent,immutablePlan);
run('showRun({...angledJob,source_pose:null,source_position_global_mm:undefined});');assert.match(get('saved-source-pose').textContent,/recorded angle 30°; resolved pose unavailable/);assert.doesNotMatch(get('saved-source-pose').textContent,/legacy fixed/);
run('showRun(savedJob);');
get('detector').value='AK02';get('source').value='cs137_point_decay_v1';run('sourceChanged();');
assert.match(get('setup-preview').textContent,/Current setup · AK02 · Cs137/);
assert.match(get('selected').textContent,/Selected run · saved-sap-gamma · SAP22 · Monoenergetic gamma beam · 662 keV/);
assert.match(get('run-plan').textContent,/"gain": 21/);
run('renderJobs({busy:false,jobs:[{...savedJob,id:"saved",status:"completed"}]});');
assert.match(get('selected').textContent,/SAP22 · Monoenergetic gamma beam · 662 keV/);
get('source').value='mono_gamma_662_axis_v1';run('sourceChanged();');
// The native SVG namespace is supplied without changing saved attribute strings.
const rendered=run("safeSvg('<svg/>')");assert.equal(rendered.namespaceURI,svgNs);
assert.equal(rendered.children[0].points,'55,160 565,35');assert.equal(rendered.children[1].children[0].textContent,'-0.003');
assert.throws(()=>run("safeSvg('<!DOCTYPE svg><svg/>')"),/Unsupported/);
const originalTree=svgDocument.documentElement;svgDocument.documentElement=xml('script');
assert.throws(()=>run("safeSvg('<svg/>')"),/Malformed|Unsupported/);svgDocument.documentElement=originalTree;
originalTree.attributes.push({name:'onload',value:'bad',prefix:null});
assert.throws(()=>run("safeSvg('<svg/>')"),/attribute/);originalTree.attributes.pop();
originalTree.namespaceURI=svgNs;originalTree.attributes.push({name:'xmlns',value:svgNs,prefix:null});
assert.equal(run("safeSvg('<svg/>')").xmlns,svgNs);originalTree.attributes.pop();originalTree.namespaceURI=null;
originalTree.prefix='foreign';assert.throws(()=>run("safeSvg('<svg/>')"),/element/);originalTree.prefix=null;
svgDocument.doctype={};assert.throws(()=>run("safeSvg('<svg/>')"),/Malformed/);svgDocument.doctype=null;
svgDocument.getElementsByTagName=()=>[{}];assert.throws(()=>run("safeSvg('<svg/>')"),/Malformed/);svgDocument.getElementsByTagName=()=>[];
// Source policy is catalog data; no isotope description is inferred in the UI.
run(`catalog.sources.push({id:'am241_point_decay_v1',label:'Am241 point decay',pose:'nominal',pose_label:'Shared nominal anchor',counts:[20,500],available:false,reason:'Acceptance pending',details:'One initial Am241 decay per primary; daughter timing remains recorded.',count_unit:'initial Am241 decays',position_global_mm:[0,37.073,.290],source_contract:{isotope:{Z:95,A:241}},acceptance:{status:'pending'}});catalog.detectors.forEach(d=>{if(d.available)d.sources.push('am241_point_decay_v1');});`);
get('detector').value='SAP22';run('detectorChanged();');
assert.equal(get('source').children.find(o=>o.value==='am241_point_decay_v1').disabled,true);
assert.throws(()=>run(`importedConfig({...config(),source:'am241_point_decay_v1',pose:'nominal',primary_count:500,seed:17})`),/unavailable/);
run("catalog.sources.find(s=>s.id==='am241_point_decay_v1').available=true;");get('source').value='am241_point_decay_v1';run('sourceChanged();');
assert.match(get('source-details').textContent,/Am241.*daughter timing/);assert.doesNotMatch(get('source-details').textContent,/Cs137/);
assert.match(get('source-identity').textContent,/95/);assert.equal(get('seed').disabled,false);
assert.equal(run("importedConfig({...config(),seed:17}).seed"),17);
for(const bad of [true,500.0+0.5,'500'])assert.throws(()=>run(`importedConfig({...config(),primary_count:${JSON.stringify(bad)}})`),/unavailable/);
run("showRun(savedJob);");assert.match(get('selected').textContent,/saved-sap-gamma.*Monoenergetic gamma beam · 662 keV/);
run(`savedArtifacts(savedJob,{artifacts:{'resolved-config.json':{sha256:'1'.repeat(64),bytes:101},'transport/truth.lh5':{sha256:'2'.repeat(64),bytes:202},'transport/stream/events-00000.jsonl':{sha256:'3'.repeat(64),bytes:303},'response/scalars.jsonl':{sha256:'4'.repeat(64),bytes:404},'response/calibration.json':{sha256:'5'.repeat(64),bytes:505},'unrelated.json':{sha256:'6'.repeat(64),bytes:606}}});`);
const artifactButtons=descendants(get('saved-artifacts')).filter(n=>n.tagName==='button').map(n=>n.textContent);
for(const name of ['COMPLETE.json','transport/truth.lh5','transport/stream/events-00000.jsonl','response/scalars.jsonl','response/calibration.json'])assert.ok(artifactButtons.includes('Download '+name),name);
assert.ok(!artifactButtons.includes('Download unrelated.json'));
assert.ok(descendants(get('saved-artifacts')).some(n=>/202 bytes.*SHA256/.test(n.textContent)));
get('source').value='mono_gamma_662_axis_v1';run('sourceChanged();');
// Exact decimal input rejects coercion and preserves the legacy Gamma contract.
assert.match(html,/<input id="count" type="text" inputmode="numeric"/);
for(const text of ['0','-1','1.5','1e3',' 500','500 ','9007199254740992','true',''])assert.throws(()=>run(`exactInteger(${JSON.stringify(text)},'Initial primaries')`),/integer|range/);
for(const n of [1,499,500,9999,10000,10001,25001])assert.equal(run(`exactInteger('${n}','Initial primaries')`),n);
assert.equal(get('count').readOnly,true);assert.equal(get('count').value,'20');
get('source').value='cs137_point_decay_v1';run('sourceChanged();');get('count').value='25001';
assert.equal(get('count').readOnly,false);assert.equal(run('config().primary_count'),25001);
assert.equal(run('importedRequest(batchRequest(config())).primary_count'),25001);
assert.throws(()=>run('importedConfig(config())'),/unavailable/);
for(const bad of [true,500.5,'500',0,9007199254740992])assert.throws(()=>run(`importedRequest(batchRequest({...config(),primary_count:${JSON.stringify(bad)}}))`),/unavailable/);
assert.throws(()=>run('importedRequest({...batchRequest(config()),extra:true})'),/fields/);
get('count').value='500';get('source').value='mono_gamma_662_axis_v1';run('sourceChanged();');
// Gamma options are offered only when the backend advertises both existing
// anchors. New typed selections bind energy; legacy inputs still resolve 662.
assert.match(html,/<div id="gamma-controls" hidden>/);
assert.match(html,/<label for="gamma-energy-keV">\s*Gamma energy · keV\s*<input id="gamma-energy-keV" type="number" min="0" step="any" value="662"/);
assert.equal(get('gamma-controls').hidden,true);assert.equal(get('gamma-energy-keV').disabled,true);
assert.equal(run("Object.hasOwn(config(),'gamma_energy_keV')"),false);
run(`const gammaControls={enabled:true,energy_keV:{default:662,minimum_exclusive:0},source_poses:['nominal','plus5mm'],fixed_primary_count:20,fixed_seed:26092631,direction_global:[0,-1,0],time_ns:0,units:{energy:'keV',length:'mm',time:'ns'},scope:'AK02 and SAP22; existing source anchors only'};
catalog.sources.find(s=>s.id==='mono_gamma_662_axis_v1').gamma_controls=gammaControls;sourceChanged();`);
assert.equal(get('gamma-controls').hidden,false);assert.equal(get('gamma-energy-keV').disabled,false);
assert.deepEqual(get('pose').children.map(o=>o.value),['nominal','plus5mm']);assert.equal(get('pose').value,'plus5mm');
assert.equal(get('gamma-energy-keV').value,'662');assert.equal(run('config().gamma_energy_keV'),662);
get('gamma-energy-keV').value='1000';get('pose').value='nominal';run("checked={check_id:'earlier-gamma'};invalidate();");
assert.equal(run('checked'),null);assert.equal(get('start').disabled,false);
assert.equal(run('config().gamma_energy_keV'),1000);assert.equal(run('config().pose'),'nominal');
assert.equal(run('config().primary_count'),20);assert.equal(run('config().seed'),26092631);
assert.match(get('setup-preview').textContent,/Monoenergetic gamma beam · 1000 keV · nominal anchor/);
for(const bad of ['', 'NaN', 'Infinity', '-Infinity', '0', '-1']){get('gamma-energy-keV').value=bad;assert.throws(()=>run('config()'),/Gamma energy.*finite positive.*keV/);}
get('gamma-energy-keV').value='1000';
for(const bad of [true,'1000',null,0,-1])assert.throws(()=>run(`importedConfig({...config(),gamma_energy_keV:${JSON.stringify(bad)}})`),/gamma energy/);
for(const bad of ['NaN','Infinity','-Infinity'])assert.throws(()=>run(`importedConfig({...config(),gamma_energy_keV:${bad}})`),/gamma energy/);
assert.throws(()=>run("importedConfig({...config(),pose:'unsupported'})"),/unavailable/);
run("const legacyGammaInput={...config(),pose:'plus5mm'};delete legacyGammaInput.gamma_energy_keV;const legacyGammaBefore=JSON.stringify(legacyGammaInput);const legacyGammaNormalized=importedConfig(legacyGammaInput);");
assert.equal(run('legacyGammaNormalized.gamma_energy_keV'),662);assert.equal(run('JSON.stringify(legacyGammaInput)'),run('legacyGammaBefore'));
run(`const gammaMarker={kind:'portable_gamma_source_configuration_v1',schema_version:1,energy_keV:1000,source_pose:'nominal',position_global_mm:[0,37.073,.290],direction_global:[0,-1,0],time_ns:0,units:{energy:'keV',length:'mm',time:'ns',direction:'dimensionless'}};
const changedGammaJob={...savedJob,name:'saved-1000-gamma',configuration_sha256:'6'.repeat(64),selection:{...config(),detector:'SAP22'},gamma_source_configuration:gammaMarker,source_position_global_mm:gammaMarker.position_global_mm};
showPose({selection:config(),source_position_global_mm:gammaMarker.position_global_mm,gamma_source_configuration:gammaMarker});showRun(changedGammaJob);`);
assert.match(get('source-pose-preview').textContent,/1000 keV · nominal anchor.*global \[0, 37.073, 0.29\] mm.*beam \[0, -1, 0\].*creation time 0 ns/);
assert.equal(JSON.parse(get('source-pose-identity').textContent).gamma_source_configuration.energy_keV,1000);
assert.match(get('selected').textContent,/saved-1000-gamma.*Monoenergetic gamma beam · 1000 keV/);
const frozenGammaPlan=get('run-plan').textContent,frozenGammaPose=get('saved-source-pose').textContent;
get('gamma-energy-keV').value='1500';get('pose').value='plus5mm';run('invalidate();');
assert.equal(get('run-plan').textContent,frozenGammaPlan);assert.equal(get('saved-source-pose').textContent,frozenGammaPose);
assert.match(get('selected').textContent,/1000 keV/);assert.doesNotMatch(get('selected').textContent,/1500 keV/);
run('showRun(savedJob);');assert.match(get('selected').textContent,/662 keV/);assert.equal(run("Object.hasOwn(savedJob.selection,'gamma_energy_keV')"),false);
get('source').value='cs137_point_decay_v1';run('sourceChanged();');
assert.equal(get('gamma-controls').hidden,true);assert.equal(get('gamma-energy-keV').disabled,true);
assert.equal(run("Object.hasOwn(config(),'gamma_energy_keV')"),false);assert.equal(run("Object.hasOwn(batchRequest(config()).selection,'gamma_energy_keV')"),false);
assert.throws(()=>run('importedConfig({...config(),gamma_energy_keV:1000})'),/gamma energy/);
assert.throws(()=>run('importedRequest(batchRequest({...config(),gamma_energy_keV:1000}))'),/gamma energy/);
get('source').value='mono_gamma_662_axis_v1';run('sourceChanged();');get('gamma-energy-keV').value='662';
console.log('Gamma backend-gated energy/anchor controls, typed finite positive inputs, legacy 662 import, gamma-only payloads, fixed count/seed and immutable saved energy/placement passed.');
// Per-batch pages retain boundary identities, signs, raw deposits and null failures.
run(`const batchJob={name:'batch-saved',configuration_sha256:'d'.repeat(64),execution_contract:'serial_batches_v3',status:'completed',selection:{detector:'AK01',source:'cs137_point_decay_v1',primary_count:25001},batching:{batch_count:3},stages:{}};
function batchFixture(batch,offset,count=1){const globalOffset=batch*10000;return {kind:'local_batch_event_page_v1',name:batchJob.name,configuration_sha256:batchJob.configuration_sha256,batch_index:batch,batch_offset:globalOffset,batch_primary_count:10000,offset,limit:100,next_offset:offset+count<10000?offset+count:null,batch_sha256:'e'.repeat(64),response_summary_sha256:'f'.repeat(64),traces:[],artifacts:[{file:'batches/b'+String(batch).padStart(10,'0')+'/response/scalars.jsonl',bytes:404,sha256:'4'.repeat(64)}],records:Array.from({length:count},(_,i)=>({batch_index:batch,global_initial_id:globalOffset+offset+i,local_initial_id:offset+i,truth:{steps:[{energy_keV:4,time_ns:500000,raw_row_index:12}]},primary:{record_kind:'decay',event_id:offset+i,pulse_count:1,deposited_energy_keV:4},pulse_groups:[{record_kind:'pulse',event_id:offset+i,group_id:0,origin_time_ns:500000,final_induced_keV:-.003,deposited_energy_keV:4,readout:null,status:'native_transport_failed'}]}))};}
`);
for(const [batch,local,global]of [[0,9999,9999],[1,0,10000],[1,9999,19999],[2,0,20000]]){
  assert.equal(run(`flatBatchRecords(pageIdentity(batchFixture(${batch},${local}),batchJob,${batch},${local}))[1].global_initial_id`),global);
  assert.deepEqual(JSON.parse(run(`JSON.stringify(primaryOptions([${global}],flatBatchRecords(batchFixture(${batch},${local})),[]))`)),[{id:String(global),label:global+' · 1 group · native failure'}]);
}
assert.throws(()=>run('pageIdentity({...batchFixture(1,0),name:"wrong"},batchJob,1,0)'),/identities/);
assert.throws(()=>run('pageIdentity({...batchFixture(1,0),batch_index:2},batchJob,1,0)'),/identities/);
run(`showRun(batchJob);result={job:batchJob,records:flatBatchRecords(batchFixture(1,0)),traces:[]};$('event').value='10000';showEvent(1);`);
assert.equal(get('result-data').children[0].children[1].children[0].textContent,'-0.003');
assert.equal(get('result-data').children[0].children[2].children[0].textContent,'Unavailable');
assert.match(get('event-record').textContent,/500000/);assert.match(get('event-record').textContent,/raw_row_index/);
assert.match(get('analysis-selection').textContent,/batch 1.*global initial ID 10000.*local initial ID 0.*pulse group 0/);
assert.match(get('analysis-filter').textContent,/evtid = 0 in batch 1.*Do not use global initial ID 10000 as raw evtid.*global_initial_id = 10000.*filter group_id = 0/);
assert.match(get('analysis-filter').textContent,/Ledger and response\/truth rows represent whole primaries and have no top-level group_id/);
assert.match(get('analysis-state').textContent,/Native transport failed.*null charge, endpoint or readout values are unknown/);
run(`result.records[1].final_induced_keV=null;result.traces=[{global_initial_id:10000,group_id:0}];showGroup();`);
assert.equal(get('result-data').children[0].children[1].children[0].textContent,'Unavailable');
assert.match(get('plots').children[0].textContent,/No saved waveform/);
run(`showEvent(0);`);assert.match(get('analysis-filter').textContent,/global_initial_id = 10000.*group_id is null in scalars/);
// Grouped file explanations preserve every supplied artifact reference and stamp.
run(`const inventoryPage=batchFixture(1,0);inventoryPage.artifacts=['transport/truth.lh5','transport/run.mac','transport/run.json','transport/stream/manifest.json','transport/stream/decays-00000000.jsonl','response/truth.jsonl','response/signals.csv','response/endpoints.jsonl','response/scalars.jsonl','response/traces.jsonl','response/run.json','response/readout-config.json','response/profile.json','receipts/response.json','other-saved-stage.json'].map((ref,i)=>({file:'batches/b0000000001/'+ref,bytes:100+i,sha256:String(i%10).repeat(64)}));const inventoryBefore=JSON.stringify(inventoryPage);batchArtifacts(batchJob,inventoryPage);`);
const allArtifactNodes=descendants(get('saved-artifacts')),allArtifactButtons=allArtifactNodes.filter(n=>n.tagName==='button');
const inventory=JSON.parse(run('JSON.stringify(inventoryPage.artifacts)'));
assert.equal(allArtifactButtons.length,inventory.length+3);
for(const stamp of inventory){assert.equal(allArtifactButtons.filter(n=>n.textContent==='Download '+stamp.file).length,1);assert.ok(allArtifactNodes.some(n=>n.textContent===stamp.file+' · '+stamp.bytes+' bytes · SHA256 '+stamp.sha256));}
assert.equal(run('JSON.stringify(inventoryPage)'),run('inventoryBefore'));
assert.ok(allArtifactNodes.some(n=>/independent injection calibration/.test(n.textContent)));
assert.ok(allArtifactNodes.some(n=>/each column’s units, coordinate transforms/.test(n.textContent)));
assert.ok(allArtifactNodes.some(n=>/signed induced-equivalent charge samples/.test(n.textContent)));
assert.ok(!allArtifactButtons.some(n=>n.clicked));
const savedAnalysisIdentity=get('analysis-selection').textContent,savedAnalysisFilter=get('analysis-filter').textContent;
get('name').value='next-run-name';run('invalidate();');
assert.equal(get('analysis-selection').textContent,savedAnalysisIdentity);assert.equal(get('analysis-filter').textContent,savedAnalysisFilter);
// Optional local acceptance uses retained science as read-only inputs; no workers.
if(process.env.GESIGNAL_TEST_SAVED_ROOT){
  const path=require('node:path'),crypto=require('node:crypto'),savedRoot=process.env.GESIGNAL_TEST_SAVED_ROOT;
  const read=file=>JSON.parse(fs.readFileSync(path.join(savedRoot,file),'utf8'));
  const rows=file=>fs.readFileSync(path.join(savedRoot,file),'utf8').trim().split('\n').filter(Boolean).map(JSON.parse);
  const plan=read('resolved-config.json'),job={name:path.basename(savedRoot),configuration_sha256:plan.configuration_sha256,execution_contract:'serial_batches_v3',status:'completed',selection:plan.resolved.selection,stages:{}};
  for(const [batch,local,global,groupIndex]of [[0,0,0,0],[0,188,188,1],[1,0,250,0]]){
    const base='batches/b'+String(batch).padStart(10,'0'),truth=rows(base+'/response/truth.jsonl').find(r=>r.local_initial_id===local),parts=rows(base+'/response/scalars.jsonl').filter(r=>r.local_initial_id===local),stamps=['radiation','event_ledger','response'].flatMap(stage=>{const receipt=read(base+'/receipts/'+stage+'.json');return Object.entries(receipt.artifacts).map(([ref,stamp])=>({file:receipt.base+'/'+ref,...stamp}));});
    const page={kind:'local_batch_event_page_v1',name:job.name,configuration_sha256:job.configuration_sha256,batch_index:batch,batch_offset:global-local,batch_primary_count:250,offset:local,limit:100,next_offset:null,batch_sha256:crypto.createHash('sha256').update(fs.readFileSync(path.join(savedRoot,base,'batch-complete.json'))).digest('hex'),response_summary_sha256:'f'.repeat(64),traces:[],artifacts:stamps,records:[{batch_index:batch,local_initial_id:local,global_initial_id:global,truth,primary:parts.find(r=>r.group_id===null),pulse_groups:parts.filter(r=>r.group_id!==null)}]};
    run(`showRun(${JSON.stringify(job)});result={job:${JSON.stringify(job)},page:pageIdentity(${JSON.stringify(page)},${JSON.stringify(job)},${batch},${local}),records:flatBatchRecords(${JSON.stringify(page)}),traces:[]};$('event').value='${global}';showEvent(${groupIndex});batchArtifacts(result.job,result.page);`);
    assert.match(get('analysis-selection').textContent,new RegExp('batch '+batch+'.*global initial ID '+global+'.*local initial ID '+local));
    assert.match(get('analysis-filter').textContent,new RegExp('evtid = '+local+'.*global_initial_id = '+global));
    assert.equal(get('result-data').children[0].children[0].children[0].textContent,global===188?'297.89953951910127':'0');
    if(global===188){assert.equal(get('result-data').children[0].children[1].children[0].textContent,'295.65372418710035');assert.match(get('analysis-filter').textContent,/group_id = 0/);}
    else{assert.match(get('analysis-filter').textContent,/group_id is null/);assert.match(get('analysis-state').textContent,/Zero deposition/);assert.equal(get('result-data').children[0].children[2].children[0].textContent,'Unavailable');}
    const nodes=descendants(get('saved-artifacts')),buttons=nodes.filter(n=>n.tagName==='button');assert.equal(buttons.length,stamps.length+3);
    const header=file=>fs.readFileSync(path.join(savedRoot,base,'response',file),'utf8').split(/\r?\n/,1)[0].split(',');
    const signalColumns=header('signals.csv');assert.ok(signalColumns.includes('global_initial_id'));assert.ok(signalColumns.includes('induced_equivalent_energy_keV'));assert.ok(!signalColumns.includes('current_nA'));
    for(const file of ['scalars.csv','endpoints.csv']){const columns=header(file);assert.ok(!columns.includes('global_initial_id'));assert.ok(columns.includes('record_json'));}
    assert.match(get('analysis-filter').textContent,/decode record_json to read global_initial_id/);
    const descriptions=nodes.filter(n=>n.tagName==='p').map(n=>n.textContent).join(' ');assert.doesNotMatch(descriptions,/signals\.csv[^.]*current/);assert.match(descriptions,/traces\.jsonl[^.]*current/);
    for(const stamp of stamps){assert.equal(buttons.filter(n=>n.textContent==='Download '+stamp.file).length,1);assert.ok(nodes.some(n=>n.textContent===stamp.file+' · '+stamp.bytes+' bytes · SHA256 '+stamp.sha256));}
    assert.equal(JSON.parse(get('event-record').textContent)[0].raw_truth.global_initial_id,global);
  }
  console.log('Retained AK01/Cs137500 zero0, positive188/group0 and batch1 global250/local0 saved-analysis contracts passed.');
}
run("showRun(savedJob);");
assert.equal(get('analysis-selection').textContent,'No saved primary selected.');

// A delayed old Check reply cannot enable Start for a changed current selection.
(async()=>{
  // Two actual poll() calls, then native-like keyboard activation of the safe
  // View stages action. API replacements below are local in-memory fixtures.
  run(`let strictState=JSON.parse(JSON.stringify(focusState)),strictLegacyState={gamma:{jobs:[]}},strictPollCalls=[];api=async(path,body)=>{strictPollCalls.push({path,body});if(path==='/api/workflow/state')return strictState;if(path==='/api/state')return strictLegacyState;throw Error('Unexpected fixture action');};renderJobs(strictState);`);
  let pollCard=get('run-detail-content').children[0],keyboardStages=findButton(pollCard,'View stages');keyboardStages.focus();
  for(let i=0;i<2;i++){await run('poll()');assert.equal(get('run-detail-content').children[0],pollCard);assert.equal(findButton(pollCard,'View stages'),keyboardStages);assert.equal(fixtureDocument.activeElement,keyboardStages);assert.equal(keyboardStages.moves,0);}
  assert.equal(run('strictPollCalls.length'),4);
  await keyboardStages.pressKey('Enter');assert.equal(run('selectedJob'),'focus-a');assert.equal(fixtureDocument.activeElement,keyboardStages);assert.equal(keyboardStages.disabled,false);
  assert.ok(JSON.parse(run('JSON.stringify(strictPollCalls)')).every(c=>['/api/workflow/state','/api/state'].includes(c.path)));
  run('strictState={...strictState,jobs:[otherFocusJob,{...focusJob,stages:{geometry:{status:"completed",elapsed_seconds:22}},error:"updated receipt"}]};');
  await run('poll()');await keyboardStages.pressKey(' ');
  assert.equal(run('selectedRun.stages.geometry.elapsed_seconds'),22);assert.equal(findButton(pollCard,'View stages'),keyboardStages);
  // Pending operations cannot be repeated or revived by unrelated polls.
  // Even disappearance/reappearance of the same logical action stays pending;
  // the original removed button never transfers focus to the new action node.
  run(`let strictActionCalls=[],strictResolveAction,strictRejectAction;api=async(path,body)=>{if(path==='/api/workflow/state')return strictState;if(path==='/api/state')return strictLegacyState;strictActionCalls.push({path,body});return new Promise((resolve,reject)=>{strictResolveAction=resolve;strictRejectAction=reject;});};`);
  const pendingResume=findButton(pollCard,'Resume saved settings');pendingResume.focus();const resumeOperation=pendingResume.pressKey('Enter');
  assert.equal(pendingResume.disabled,true);assert.equal(run('strictActionCalls.length'),1);
  run('strictState={...strictState,busy:true};');await run('poll()');await pendingResume.click();
  assert.equal(pendingResume.disabled,true);assert.equal(run('strictActionCalls.length'),1);assert.equal(get('start').disabled,true);assert.equal(get('check').disabled,true);
  run('strictState={busy:true,jobs:[otherFocusJob,{...focusJob,status:"running"}]};');await run('poll()');
  assert.equal(pendingResume.isConnected,false);assert.equal(fixtureDocument.activeElement,fixtureDocument.body);
  run('strictState={busy:false,jobs:[otherFocusJob,{...focusJob,error:"new polling diagnostic"}]};');await run('poll()');
  const returnedResume=findButton(pollCard,'Resume saved settings');assert.notEqual(returnedResume,pendingResume);assert.equal(returnedResume.disabled,true);await returnedResume.click();assert.equal(run('strictActionCalls.length'),1);
  run('strictResolveAction({});');await resumeOperation;assert.equal(returnedResume.disabled,false);assert.equal(fixtureDocument.activeElement,fixtureDocument.body);
  assert.deepEqual(JSON.parse(run('JSON.stringify(strictActionCalls[0])')),{path:'/api/workflow/resume',body:{name:'focus-a'}});
  run('strictState={busy:true,jobs:[otherFocusJob,{...focusJob,status:"dispatch_uncertain",can_recover_launch:true}]};');await run('poll()');
  const pendingRecover=findButton(pollCard,'Recover not-launched failure');pendingRecover.focus();const recoverOperation=pendingRecover.pressKey('Enter');
  await run('poll()');await pendingRecover.click();assert.equal(pendingRecover.disabled,true);assert.equal(run('strictActionCalls.length'),2);
  run('strictState={busy:true,jobs:[otherFocusJob,{...focusJob,status:"dispatch_uncertain",can_recover_launch:false,can_inspect_failure:false}]};');await run('poll()');
  assert.equal(pendingRecover.isConnected,false);assert.equal(fixtureDocument.activeElement,fixtureDocument.body);assert.ok(findButton(pollCard,'Verify saved execution'));assert.equal(findButton(pollCard,'Verify existing completion'),undefined);
  run('strictState={busy:false,jobs:[otherFocusJob,{...focusJob,status:"launch_failed",can_verify_saved_execution:false,can_continue_prefix:false}]};strictResolveAction(strictState.jobs[1]);');await recoverOperation;
  assert.equal(findButton(pollCard,'Recover not-launched failure'),undefined);assert.equal(findButton(pollCard,'Resume saved settings'),undefined);assert.equal(fixtureDocument.activeElement,fixtureDocument.body);
  assert.deepEqual(JSON.parse(run('JSON.stringify(strictActionCalls[1])')),{path:'/api/workflow/recover-launch',body:{name:'focus-a'}});
  for(const [label,stateCode,expectedPath]of [
    ['Verify saved execution','{...focusJob}','/api/workflow/verify'],
    ['Verify existing completion','{...focusJob,status:"dispatch_uncertain",can_recover_launch:false,can_verify_saved_execution:false,can_inspect_failure:false}','/api/workflow/verify']
  ]){
    run(`strictState={busy:false,jobs:[otherFocusJob,${stateCode}]};`);await run('poll()');const verify=findButton(pollCard,label);assert.ok(verify);verify.focus();const verification=verify.pressKey('Enter'),count=run('strictActionCalls.length');
    await run('poll()');await run('poll()');assert.equal(findButton(pollCard,label),verify);assert.equal(verify.disabled,true);await verify.click();assert.equal(run('strictActionCalls.length'),count);
    run('strictResolveAction(strictState.jobs[1]);');await verification;assert.equal(verify.disabled,false);assert.equal(fixtureDocument.activeElement,verify);
    assert.deepEqual(JSON.parse(run(`JSON.stringify(strictActionCalls[${count-1}])`)),{path:expectedPath,body:{name:'focus-a'}});
  }
  // PHYS-01/W1/IND: both Verify presentations operate on the same endpoint and
  // run identity. They are mutually exclusive and share one pending action key.
  const verifyLabels=['Verify saved execution','Verify existing completion'];
  const onlyVerify=(card,label)=>{const present=card.children.filter(n=>n.tagName==='button'&&verifyLabels.includes(n.textContent));assert.equal(present.length,1);assert.equal(present[0].textContent,label);return present[0];};
  run('strictState={busy:false,jobs:[otherFocusJob,{...focusJob,status:"dispatch_uncertain",can_recover_launch:false,can_verify_saved_execution:true,can_inspect_failure:true}]};');await run('poll()');
  const savedVerify=onlyVerify(pollCard,'Verify saved execution'),sharedVerifyKey=savedVerify.runActionKey;assert.match(sharedVerifyKey,/\/action:workflow-verify$/);assert.ok(findButton(pollCard,'Inspect denied launch'));
  savedVerify.focus();const savedVerifyOperation=savedVerify.pressKey('Enter'),savedVerifyCount=run('strictActionCalls.length');
  for(const savedAllowed of [false,true,false]){
    run(`strictState.jobs[1]={...strictState.jobs[1],can_verify_saved_execution:${savedAllowed}};`);await run('poll()');
    const currentVerify=onlyVerify(pollCard,savedAllowed?'Verify saved execution':'Verify existing completion');assert.equal(currentVerify,savedVerify);assert.equal(currentVerify.runActionKey,sharedVerifyKey);assert.equal(currentVerify.disabled,true);
    await currentVerify.click();await currentVerify.onclick();assert.equal(run('strictActionCalls.length'),savedVerifyCount);assert.ok(findButton(pollCard,'Inspect denied launch'));
  }
  run('strictResolveAction(strictState.jobs[1]);');await savedVerifyOperation;assert.equal(onlyVerify(pollCard,'Verify existing completion'),savedVerify);assert.equal(savedVerify.disabled,false);assert.equal(run('pendingActions.size'),0);
  assert.match(get('notice').textContent,/Saved execution verified/);assert.deepEqual(JSON.parse(run('JSON.stringify(strictActionCalls.at(-1))')),{path:'/api/workflow/verify',body:{name:'focus-a'}});
  const fallbackVerify=onlyVerify(pollCard,'Verify existing completion');fallbackVerify.focus();const fallbackVerifyOperation=fallbackVerify.pressKey('Enter'),fallbackVerifyCount=run('strictActionCalls.length');
  for(const savedAllowed of [true,false,true]){
    run(`strictState.jobs[1]={...strictState.jobs[1],can_verify_saved_execution:${savedAllowed}};`);await run('poll()');
    const currentVerify=onlyVerify(pollCard,savedAllowed?'Verify saved execution':'Verify existing completion');assert.equal(currentVerify,fallbackVerify);assert.equal(currentVerify.runActionKey,sharedVerifyKey);assert.equal(currentVerify.disabled,true);await currentVerify.click();assert.equal(run('strictActionCalls.length'),fallbackVerifyCount);
  }
  run('strictRejectAction(Error("fixture shared Verify rejected"));');await fallbackVerifyOperation;
  assert.equal(onlyVerify(pollCard,'Verify saved execution'),fallbackVerify);assert.equal(fallbackVerify.disabled,false);assert.equal(run('pendingActions.size'),0);assert.match(get('notice').textContent,/fixture shared Verify rejected/);
  // Withdrawing both Verify permissions removes that action. Recovery/Inspect
  // retain their original permissions; a later Verify keeps its pending key
  // until completion and never inherits focus from the removed action node.
  fallbackVerify.focus();const revokedVerifyOperation=fallbackVerify.pressKey('Enter'),revokedVerifyCount=run('strictActionCalls.length');
  run('strictState.jobs[1]={...strictState.jobs[1],can_verify_saved_execution:false,can_recover_launch:true};');await run('poll()');
  assert.equal(pollCard.children.filter(n=>verifyLabels.includes(n.textContent)).length,0);assert.equal(fallbackVerify.isConnected,false);assert.equal(fixtureDocument.activeElement,fixtureDocument.body);assert.ok(findButton(pollCard,'Recover not-launched failure'));assert.equal(findButton(pollCard,'Inspect denied launch'),undefined);
  run('strictState.jobs[1]={...strictState.jobs[1],can_recover_launch:false,can_inspect_failure:true};');await run('poll()');
  const reappearedVerify=onlyVerify(pollCard,'Verify existing completion');assert.notEqual(reappearedVerify,fallbackVerify);assert.equal(reappearedVerify.runActionKey,sharedVerifyKey);assert.equal(reappearedVerify.disabled,true);await reappearedVerify.click();assert.equal(run('strictActionCalls.length'),revokedVerifyCount);assert.equal(fixtureDocument.activeElement,fixtureDocument.body);assert.ok(findButton(pollCard,'Inspect denied launch'));
  run('strictState.jobs[1]={...strictState.jobs[1],can_recover_launch:true};');await run('poll()');assert.equal(reappearedVerify.isConnected,false);assert.equal(reappearedVerify.disabled,true);
  run('strictResolveAction(strictState.jobs[1]);');await revokedVerifyOperation;
  assert.equal(pollCard.children.filter(n=>verifyLabels.includes(n.textContent)).length,0);assert.equal(run('pendingActions.size'),0);assert.equal(fixtureDocument.activeElement,fixtureDocument.body);assert.equal(reappearedVerify.disabled,true);assert.ok(findButton(pollCard,'Recover not-launched failure'));
  console.log('STRICT-03 shared Verify identity: exclusive presentation, both held label directions, single POST, success/rejection, revocation/reappearance and original Recover/Inspect permissions passed.');
  run('strictState={busy:false,jobs:[otherFocusJob,focusJob]};');await run('poll()');
  run('showRun(otherFocusJob);renderJobs(strictState);');const disappearingCard=get('run-detail-content').children[0],disappearingResume=findButton(disappearingCard,'Resume saved settings');disappearingResume.focus();const disappearingOperation=disappearingResume.pressKey('Enter'),disappearingCount=run('strictActionCalls.length');
  run('strictState={busy:false,jobs:[focusJob]};');await run('poll()');assert.equal(disappearingCard.isConnected,false);
  run('strictState={busy:false,jobs:[otherFocusJob,focusJob]};');await run('poll()');
  run('showRun(otherFocusJob);renderJobs(strictState);');const reappearingResume=findButton(get('run-detail-content').children[0],'Resume saved settings');assert.notEqual(reappearingResume,disappearingResume);assert.equal(reappearingResume.disabled,true);await reappearingResume.click();assert.equal(run('strictActionCalls.length'),disappearingCount);
  run('strictResolveAction({});');await disappearingOperation;assert.equal(reappearingResume.disabled,false);assert.equal(fixtureDocument.activeElement,fixtureDocument.body);
  run('strictState={busy:false,jobs:[otherFocusJob,focusJob]};');await run('poll()');
  run('showRun(focusJob);renderJobs(strictState);');pollCard=get('run-detail-content').children[0];const currentContinuation=pollCard.children.find(n=>n.tagName==='label').children[0];currentContinuation.focus();await run('poll()');
  currentContinuation.value='after-poll-input';currentContinuation.oninput();currentContinuation.setSelectionRange(4,9);
  const continueButton=findButton(pollCard,'Continue from verified transport');const continuationOperation=continueButton.click();
  assert.deepEqual(JSON.parse(run('JSON.stringify(strictActionCalls.at(-1))')),{path:'/api/workflow/continue-prefix',body:{name:'focus-a',new_name:'after-poll-input'}});
  run('strictResolveAction(strictState.jobs[1]);');await continuationOperation;assert.equal(fixtureDocument.activeElement,currentContinuation);assert.deepEqual([currentContinuation.selectionStart,currentContinuation.selectionEnd],[4,9]);
  currentContinuation.value='';currentContinuation.oninput();await run('poll()');assert.equal(currentContinuation.value,'');
  const emptyContinuation=continueButton.click();assert.deepEqual(JSON.parse(run('JSON.stringify(strictActionCalls.at(-1))')),{path:'/api/workflow/continue-prefix',body:{name:'focus-a',new_name:''}});
  run('strictRejectAction(Error("empty name refused by fixture"));');await emptyContinuation;assert.equal(currentContinuation.value,'');
  run('strictLegacyState=JSON.parse(JSON.stringify(legacyFocusState));');await run('poll()');const currentLegacyVerify=findButton(get('legacy-runs').children[0],'Verify saved completion');currentLegacyVerify.focus();const legacyOperation=currentLegacyVerify.pressKey('Enter'),legacyCount=run('strictActionCalls.length');
  await run('poll()');await currentLegacyVerify.click();assert.equal(currentLegacyVerify.disabled,true);assert.equal(run('strictActionCalls.length'),legacyCount);
  run('strictRejectAction(Error("fixture verification refused"));');await legacyOperation;assert.equal(currentLegacyVerify.disabled,false);assert.equal(fixtureDocument.activeElement,currentLegacyVerify);assert.match(get('notice').textContent,/fixture verification refused/);
  assert.deepEqual(JSON.parse(run('JSON.stringify(strictActionCalls.at(-1))')),{path:'/api/gamma-verify',body:{job_id:'legacy-focus'}});
  assert.equal(run('pendingActions.size'),0);
  run('renderJobs({busy:false,jobs:[]});renderLegacy({gamma:{jobs:[]}});showRun(savedJob);');
  console.log('STRICT-03 two polls, Enter/Space View stages, pending Resume/Recover/Verify/legacy Verify, removal/reappearance, current continuation input and denied action contracts passed.');
  // Desktop feedback follows the normal Check -> edit -> recheck path. Status
  // polls preserve the latest real action error and the selected saved record.
  get('detector').value='SAP22';get('source').value='cs137_point_decay_v1';run('sourceChanged();');get('angle-deg').value='0';run('invalidate();');
  run(`const feedbackJob={...savedJob,id:'feedback-saved',status:'stopped',can_verify_saved_execution:true};
  let feedbackState={busy:false,jobs:[feedbackJob]},feedbackResolve,feedbackReject,feedbackCalls=[];
  api=(path,body)=>{feedbackCalls.push({path,body});if(path==='/api/workflow/state')return Promise.resolve(feedbackState);if(path==='/api/state')return Promise.resolve({gamma:{jobs:[]}});if(path==='/api/workflow/verify')return Promise.reject(Error('Saved verification fixture error'));return new Promise((resolve,reject)=>{feedbackResolve=resolve;feedbackReject=reject;});};
  renderJobs(feedbackState);showRun(feedbackJob);
  result={job:feedbackJob,records:[{record_kind:'decay',event_id:7,deposited_energy_keV:4,pulse_count:1},{record_kind:'pulse',event_id:7,group_id:3,origin_time_ns:5000,deposited_energy_keV:4,final_induced_keV:-4,readout:null},{record_kind:'decay',event_id:8,deposited_energy_keV:0,pulse_count:0,zero_deposit:true}],traces:[]};$('event').value='7';showEvent(1);`);
  const feedbackResult=run('result'),feedbackSaved=run('JSON.stringify(selectedRun)'),feedbackPlan=get('run-plan').textContent,feedbackRecord=get('event-record').textContent;
  const feedbackButton=get('check');feedbackButton.tagName='button';feedbackButton.focus();
  assert.equal(get('start').disabled,false);assert.match(get('run-readiness').textContent,/Start simulation checks/);
  const feedbackCheck=feedbackButton.pressKey('Enter');
  assert.equal(get('start').disabled,true);assert.match(get('run-readiness').textContent,/Checking or starting/);
  assert.equal(run('feedbackCalls.at(-1).path'),'/api/workflow/check-batches');assert.equal(run('feedbackCalls.at(-1).body.request.selection.detector'),'SAP22');
  const pendingFeedbackCalls=run('feedbackCalls.length');await feedbackButton.click();await run("$('start').onclick()");assert.equal(run('feedbackCalls.length'),pendingFeedbackCalls);
  // Model the browser moving focus to body when a focused button disables.
  fixtureDocument.activeElement=fixtureDocument.body;
  run("const feedbackReply=()=>({kind:'local_scenario_batch_execution_v3',schema_version:3,execution_enabled:true,check_id:'feedback-checked',resolved:{selection:config(),batching:{batch_count:1}}});feedbackResolve(feedbackReply());");await feedbackCheck;
  assert.equal(fixtureDocument.activeElement,feedbackButton);assert.equal(get('start').disabled,false);assert.match(get('run-readiness').textContent,/Start simulation checks/);
  assert.match(get('notice').textContent,/Exact count checked.*Run uses this checked plan/);
  const readyWrites=get('run-readiness').textWrites;await run('poll()');await run('poll()');assert.equal(get('run-readiness').textWrites,readyWrites);
  get('name').value='feedback-next-edited';run('invalidate();');
  assert.equal(run('checked'),null);assert.equal(get('start').disabled,false);assert.match(get('notice').textContent,/Settings changed.*Start simulation will check/);assert.doesNotMatch(get('notice').textContent,/Run uses this checked plan/);
  assert.match(get('run-readiness').textContent,/checks the environment and settings/);
  assert.equal(run('result'),feedbackResult);assert.equal(run('JSON.stringify(selectedRun)'),feedbackSaved);assert.equal(get('run-plan').textContent,feedbackPlan);assert.equal(get('event-record').textContent,feedbackRecord);assert.equal(get('event').value,'7');assert.equal(get('group').value,'1');
  assert.equal(get('result-data').children[0].children[1].children[0].textContent,'-4');assert.equal(get('result-data').children[0].children[2].children[0].textContent,'Unavailable');assert.equal(run('result.records.length'),3);assert.equal(run('result.records[2].zero_deposit'),true);
  feedbackButton.focus();const movedFocusCheck=feedbackButton.pressKey('Enter');get('event').focus();run('feedbackResolve(feedbackReply());');await movedFocusCheck;
  assert.equal(fixtureDocument.activeElement,get('event'));assert.equal(get('start').disabled,false);
  const feedbackVerify=findButton(get('run-detail-content').children[0],'Verify saved execution');await feedbackVerify.click();
  assert.match(get('notice').textContent,/Saved verification fixture error/);assert.equal(get('notice').className,'notice error');assert.ok(run('checked'));
  await run('poll()');await run('poll()');get('setting-gain').value='4';run('invalidate();');
  assert.equal(get('notice').textContent,'Saved verification fixture error');assert.equal(get('notice').className,'notice error');assert.equal(run('checked'),null);assert.equal(get('start').disabled,false);
  const failedFeedbackCheck=run("$('check').onclick()");run("feedbackReject(Error('Current Check fixture error'));");await failedFeedbackCheck;
  await run('poll()');await run('poll()');assert.equal(get('notice').textContent,'Current Check fixture error');assert.equal(get('notice').className,'notice error');assert.equal(run('checked'),null);
  const importFeedbackCheck=run("$('check').onclick()");run('feedbackResolve(feedbackReply());');await importFeedbackCheck;
  run("$('import').files=[{size:100,text:async()=>JSON.stringify({...config(),extra:true})}];");await run("$('import').onchange()");
  assert.match(get('notice').textContent,/Configuration fields do not match/);const importFailure=get('notice').textContent;assert.ok(run('checked'));
  await run('poll()');await run('poll()');get('name').value='feedback-after-import';run('invalidate();');assert.equal(get('notice').textContent,importFailure);assert.equal(get('notice').className,'notice error');assert.equal(get('start').disabled,false);
  const informationFeedbackCheck=run("$('check').onclick()");run('feedbackResolve(feedbackReply());');await informationFeedbackCheck;
  run("notice('Saved operation information retained.');");get('name').value='feedback-after-info';run('invalidate();');assert.equal(get('notice').textContent,'Saved operation information retained.');
  // W1: a recheck clears authorization before an edit. Its old owned success
  // must still clear immediately, even when the obsolete held request rejects.
  const retryBaseCheck=run("$('check').onclick()");run('feedbackResolve(feedbackReply());');await retryBaseCheck;
  assert.match(get('notice').textContent,/Exact count checked.*Run uses this checked plan/);assert.equal(run('noticeIsCheckedPlan'),true);
  feedbackButton.focus();const rejectedRetryCheck=feedbackButton.pressKey('Enter');
  assert.equal(run('checked'),null);assert.equal(run('busy'),true);assert.equal(get('start').disabled,true);assert.equal(run('noticeIsCheckedPlan'),true);
  get('name').value='feedback-held-retry-reject';get('name').focus();run('invalidate();');
  assert.equal(run('noticeIsCheckedPlan'),false);assert.match(get('notice').textContent,/Settings changed.*Start simulation will check/);assert.doesNotMatch(get('notice').textContent,/Run uses this checked plan/);assert.equal(get('start').disabled,true);
  const clearedRetryNotice=get('notice').textContent;run("feedbackReject(Error('Obsolete held Check rejection'));");await rejectedRetryCheck;await run('poll()');
  assert.equal(run('checked'),null);assert.equal(run('busy'),false);assert.equal(get('start').disabled,false);assert.equal(get('notice').textContent,clearedRetryNotice);assert.equal(fixtureDocument.activeElement,get('name'));
  assert.match(get('run-readiness').textContent,/Start simulation checks/);
  const successRetryBaseCheck=run("$('check').onclick()");run('feedbackResolve(feedbackReply());');await successRetryBaseCheck;
  assert.equal(get('start').disabled,false);feedbackButton.focus();const successfulRetryCheck=feedbackButton.pressKey('Enter');run('const staleFeedbackReply=feedbackReply();');
  get('name').value='feedback-held-retry-success';get('name').focus();run('invalidate();');assert.doesNotMatch(get('notice').textContent,/Run uses this checked plan/);assert.equal(run('noticeIsCheckedPlan'),false);
  run('feedbackResolve(staleFeedbackReply);');await successfulRetryCheck;await run('poll()');
  assert.equal(run('checked'),null);assert.equal(get('start').disabled,false);assert.match(get('notice').textContent,/Selection changed while Check was pending/);assert.doesNotMatch(get('notice').textContent,/Run uses this checked plan/);assert.equal(fixtureDocument.activeElement,get('name'));
  console.log('W1 repeated Check: held edit immediately clears old owned success; obsolete rejection and successful reply retain disabled Run, generation fences and current name focus; poll never revives the old notice.');
  const activeFeedbackCheck=run("$('check').onclick()");run('feedbackResolve(feedbackReply());');await activeFeedbackCheck;
  run('feedbackState={...feedbackState,busy:true};');await run('poll()');assert.equal(get('start').disabled,true);assert.match(get('run-readiness').textContent,/Existing work is active or needs inspection.*My runs/);
  const activeFeedbackCalls=run('feedbackCalls.length');await run("$('start').onclick()");await run("$('check').onclick()");assert.equal(run('feedbackCalls.length'),activeFeedbackCalls);
  run('feedbackState={...feedbackState,busy:false};');await run('poll()');assert.equal(get('start').disabled,false);assert.match(get('run-readiness').textContent,/Start simulation checks/);
  get('detector').value='large-model';run('detectorChanged();');assert.equal(get('start').disabled,true);assert.match(get('run-readiness').textContent,/View only.*Radius 40 mm.*larger cryostat.*supported setup/);
  get('detector').value='SAP22';run('detectorChanged();');run('currentSource().available=false;controls();');assert.equal(get('start').disabled,true);assert.match(get('run-readiness').textContent,/combination is unavailable.*supported setup/);
  run('delete currentSource().available;catalog.cryostats[0].available=false;controls();');assert.equal(get('start').disabled,true);assert.match(get('run-readiness').textContent,/combination is unavailable/);run('catalog.cryostats[0].available=true;controls();');
  // An edited view-only choice cannot receive focus when a stale Check ends.
  feedbackButton.focus();const revokedFeedbackCheck=feedbackButton.pressKey('Enter');get('detector').value='large-model';run('detectorChanged();');fixtureDocument.activeElement=fixtureDocument.body;
  run('feedbackResolve(feedbackReply());');await revokedFeedbackCheck;assert.equal(feedbackButton.disabled,true);assert.equal(fixtureDocument.activeElement,fixtureDocument.body);assert.equal(run('checked'),null);
  get('detector').value='SAP22';run('detectorChanged();');
  console.log('Desktop readiness: normal Check/Enter, edit invalidation, unchanged status writes, action/Check/import error ownership, moved/revoked focus, active/view-only/unavailable gates and exact saved settings/signs/nulls/zeros passed.');
  // Every Download requests exact bytes; viewing keeps the default route.
  run("let artifactRequests=[];fetch=async(url,options)=>{artifactRequests.push({url,options});return {ok:true,blob:async()=>({})};};");
  await run("download('fixture','response/summary.html')");
  await run("artifact('fixture','response/summary.html')");
  assert.match(run('artifactRequests[0].url'),/download=1/);
  assert.doesNotMatch(run('artifactRequests[1].url'),/download=/);
  assert.equal(run("artifactRequests[0].options.headers['X-Control-Token']"),'fixture');
  // The same checked nonzero pose reaches Start and remains attached to saved
  // Stop/Resume work when the next form changes. No real worker is launched.
  get('detector').value='SAP22';get('source').value='cs137_point_decay_v1';run('sourceChanged();');get('angle-deg').value='30';run('invalidate();');
  run("let resolveAngleCheck,angleCheckRequests=[];api=(path,body)=>{angleCheckRequests.push({path,body});return new Promise(resolve=>resolveAngleCheck=resolve);};");
  const staleAngleCheck=run("$('check').onclick()");assert.equal(run('angleCheckRequests[0].body.request.selection.angle_deg'),30);
  get('angle-deg').value='-30';run("invalidate();resolveAngleCheck({kind:'local_scenario_batch_execution_v3',schema_version:3,execution_enabled:true,check_id:'stale-angle',resolved:{selection:{angle_deg:30},source_pose:sourcePose30,batching:{batch_count:1}}});");await staleAngleCheck;
  assert.equal(run('checked'),null);assert.equal(get('start').disabled,false);assert.match(get('source-pose-preview').textContent,/Start simulation checks/);
  get('angle-deg').value='30';run('invalidate();');
  const pendingAngle=run("$('check').onclick()");run("resolveAngleCheck({kind:'local_scenario_batch_execution_v3',schema_version:3,execution_enabled:false,resolved:{selection:config(),source_pose:sourcePose30,source_position_global_mm:sourcePose30.position_global_mm,batching:{batch_count:1}}});");await pendingAngle;
  assert.equal(get('start').disabled,true);assert.equal(run('checked.execution_enabled'),false);
  assert.match(get('run-readiness').textContent,/cannot run yet.*nonzero-angle acceptance is pending.*zero-angle/);
  assert.match(get('notice').textContent,/Nonzero-angle execution is unavailable/);
  assert.match(get('source-pose-preview').textContent,/angle 30°/);
  const callsBeforePendingStart=run('angleCheckRequests.length');await run("$('start').onclick()");assert.equal(run('angleCheckRequests.length'),callsBeforePendingStart);
  const checkedAngle=run("$('check').onclick()");run("resolveAngleCheck({kind:'local_scenario_batch_execution_v3',schema_version:3,execution_enabled:true,check_id:'checked-angle',resolved:{selection:config(),source_pose:sourcePose30,source_position_global_mm:sourcePose30.position_global_mm,batching:{batch_count:1}}});");await checkedAngle;
  assert.equal(run('checked.resolved.selection.angle_deg'),30);assert.match(get('source-pose-preview').textContent,/Checked effective source pose · angle 30°/);
  run("let angleActionCalls=[];const angleStartedJob={...angledJob,id:'angle-job',status:'stopped',execution_contract:'serial_batches_v3',batching:{batch_count:1}};api=async(path,body)=>{angleActionCalls.push({path,body});return path==='/api/workflow/state'?{busy:false,jobs:[angleStartedJob]}:path==='/api/state'?{gamma:{jobs:[]}}:angleStartedJob;};");
  await run("$('start').onclick()");
  assert.equal(run('angleActionCalls[0].path'),'/api/workflow/start');assert.deepEqual(JSON.parse(run('JSON.stringify(angleActionCalls[0].body)')),{check_id:'checked-angle'});
  assert.match(get('saved-source-pose').textContent,/angle 30°/);get('angle-deg').value='-30';run('invalidate();');assert.match(get('saved-source-pose').textContent,/angle 30°/);
  const resumeAngle=get('run-detail-content').children[0].children.find(n=>n.textContent==='Resume saved settings');assert.ok(resumeAngle);await resumeAngle.onclick();
  assert.deepEqual(JSON.parse(run("JSON.stringify(angleActionCalls.find(c=>c.path==='/api/workflow/resume').body)")),{name:'saved-sap-angle'});assert.equal(get('angle-deg').value,'-30');assert.match(get('saved-source-pose').textContent,/angle 30°/);
  // Loading/exporting retains the optional angle; legacy explicit zero is
  // normalized without mutating the imported object or replacing a bad setup.
  run("const angleImport={...config(),angle_deg:30};$('import').files=[{size:100,text:async()=>JSON.stringify(batchRequest(angleImport))}];");
  await run("$('import').onchange()");assert.equal(get('angle-deg').value,'30');assert.equal(run('batchRequest(config()).selection.angle_deg'),30);
  run("$('import').files=[{size:100,text:async()=>JSON.stringify(batchRequest({...angleImport,angle_deg:true}))}];");await run("$('import').onchange()");assert.equal(get('angle-deg').value,'30');assert.match(get('notice').textContent,/source angle is unavailable/);
  run("const zeroImport={...angleImport,angle_deg:0};const normalizedZero=importedConfig(zeroImport,true);");assert.equal(run('zeroImport.angle_deg'),0);assert.equal(run("Object.hasOwn(normalizedZero,'angle_deg')"),false);
  get('angle-deg').value='0';run('invalidate();');
  run("let resolveCheck;api=()=>new Promise(resolve=>resolveCheck=resolve);");
  const pending=run("$('check').onclick()");
  get('detector').value='SAP22';run("invalidate();resolveCheck({check_id:'old',resolved:{selection:{detector:'AK02'}}});");
  await pending;assert.equal(run('checked'),null);assert.equal(get('start').disabled,false);
  for(const [id,value]of [['name','changed-name'],['setting-gain','4'],['source','am241_point_decay_v1']]){
    const old=run("$('check').onclick()");get(id).value=value;
    run(id==='source'?"sourceChanged();":"invalidate();");
    run("resolveCheck({check_id:'stale',resolved:{selection:{detector:'AK02'}}});");await old;
    assert.equal(run('checked'),null);assert.equal(get('start').disabled,false);
  }
  const current=run("$('check').onclick()");run("resolveCheck({kind:'local_scenario_batch_execution_v3',schema_version:3,execution_enabled:true,check_id:'new',resolved:{selection:{detector:'SAP22'},batching:{batch_count:1}}});");await current;
  assert.equal(run('checked.check_id'),'new');assert.equal(get('start').disabled,false);
  let requestedRoute;
  run("let catalogChecks=[];api=(path,body)=>{catalogChecks.push({path,body});return new Promise(resolve=>resolveCheck=resolve);};");
  get('detector').value='AK01';run('detectorChanged();');
  const catalogPending=run("$('check').onclick()");
  assert.equal(run('catalogChecks[0].path'),'/api/workflow/check-batches');assert.equal(run('catalogChecks[0].body.request.schema_version'),2);assert.equal(run('catalogChecks[0].body.request.selection.detector'),'AK01');
  run("resolveCheck({kind:'local_scenario_batch_execution_v3',schema_version:3,execution_enabled:true,check_id:'shared-new',resolved:{selection:{detector:'AK01'},batching:{batch_count:1}}});");
  await catalogPending;assert.equal(run('checked.check_id'),'shared-new');
  get('detector').value='large-model';run('detectorChanged();');
  assert.equal(run('checked'),null);assert.equal(get('start').disabled,true);
  get('detector').value='SAP22';run('detectorChanged();');
  run("api=()=>new Promise(resolve=>resolveCheck=resolve);");
  // View-only selection while Check is pending refuses even an otherwise valid reply.
  run("catalog.detectors.push({id:'view-only',available:false,sources:[],reason:'Pending connector'});");
  const pendingView=run("$('check').onclick()");get('detector').value='view-only';run('detectorChanged();resolveCheck({check_id:"stale-view",resolved:{}});');
  await pendingView;assert.equal(run('checked'),null);assert.equal(get('check').disabled,true);assert.equal(get('start').disabled,true);
  run("let actionCalls=0;api=async()=>{actionCalls++;return {};};");
  await run("$('check').onclick()");await run("$('start').onclick()");run("$('save').onclick()");
  assert.equal(run('actionCalls'),0);
  get('detector').value='SAP22';run('detectorChanged();');assert.equal(get('check').disabled,false);
  // Slow imports never overwrite an edited setup or launch during active work.
  run("let resolveImport;const importText=JSON.stringify(config());$('import').files=[{size:100,text:()=>new Promise(resolve=>resolveImport=resolve)}];");
  const oldImport=run("$('import').onchange()");get('name').value='name-edited';run('invalidate();resolveImport(importText);');await oldImport;
  assert.equal(get('name').value,'name-edited');assert.match(get('notice').textContent,/changed while loading/);
  const activeImport=run("$('import').onchange()");run('active=true;resolveImport(importText);');await activeImport;
  assert.equal(get('name').value,'name-edited');assert.equal(run('checked'),null);run('active=false;controls();');
  // Preview replies are fenced by model identity; unavailable saved bytes stay explicit.
  run("let previewReplies=[];fetch=()=>new Promise(resolve=>previewReplies.push(resolve));");
  const oldPreview=run("loadModelPreview(catalog.detectors[0])");
  get('detector').value='GeRC02';run('detectorChanged();');
  run("previewReplies[1]({ok:true,blob:async()=>({})});");
  await Promise.resolve();await Promise.resolve();assert.equal(get('model-preview').alt,'GeRC02 saved catalog geometry');
  assert.match(get('model-variant').textContent,/frozen catalog Ge30min base.*Li50min/);
  run("previewReplies[0]({ok:true,blob:async()=>({})});");await oldPreview;
  assert.equal(get('model-preview').alt,'GeRC02 saved catalog geometry');
  const failedPreview=run("loadModelPreview(currentDetector())");run("previewReplies[2]({ok:false});");await failedPreview;
  assert.equal(get('model-preview-box').hidden,true);assert.match(get('model-preview-status').textContent,/parameters remain available/);assert.equal(get('model-preview-fallback').hidden,false);
  // A slow old report cannot replace a newer run; native failure stays null.
  run("let reports=[];artifact=(name,file)=>new Promise((resolve,reject)=>reports.push({name,file,resolve,reject}));const newerJob={...savedJob,name:'newer-run',configuration_sha256:'b'.repeat(64)};");
  const oldReport=run('openResult(savedJob)'),newReport=run('openResult(newerJob)');
  run("reports[2].resolve({json:async()=>({cases:[{initial_primary_id:3,event_id:3,zero_ge:false,status:'native_failed',truth_ge_edep_keV:4,final_induced_keV:null,readout:null}],artifacts:{'summary.html':'c'.repeat(64)}})});reports[3].resolve({json:async()=>({configuration_sha256:newerJob.configuration_sha256,artifacts:{'response/summary.html':{sha256:'c'.repeat(64)}}})});");
  await newReport;assert.match(get('result-heading').textContent,/newer-run/);assert.match(get('plots').children[0].textContent,/No saved waveform/);
  assert.equal(get('result-data').children[0].children[1].children[0].textContent,'Unavailable');
  run("reports[0].resolve({json:async()=>({cases:[],artifacts:{'summary.html':'c'.repeat(64)}})});reports[1].resolve({json:async()=>({configuration_sha256:savedJob.configuration_sha256,artifacts:{'response/summary.html':{sha256:'c'.repeat(64)}}})});");
  await oldReport;assert.match(get('result-heading').textContent,/newer-run/);
  // Delayed scalar/trace reads from an old Cs report are fenced too.
  const oldCs=run('openResult(savedJob)');run("reports[4].resolve({json:async()=>({artifacts:{'summary.html':'c'.repeat(64)}})});reports[5].resolve({json:async()=>({configuration_sha256:savedJob.configuration_sha256,artifacts:{'response/summary.html':{sha256:'c'.repeat(64)}}})});");
  for(let tick=0;tick<8;tick++)await Promise.resolve();assert.equal(run('reports.length'),8);
  run('showRun(newerJob);');
  run("reports[6].resolve({text:async()=>JSON.stringify({record_kind:'decay',event_id:1,pulse_count:0})});reports[7].resolve({text:async()=>''});");
  await oldCs;assert.equal(run('selectedJob'),'newer-run');assert.equal(run('result'),null);
  const staleError=run('openResult(savedJob)');run("showRun(newerJob);reports[8].reject(Error('Old result unavailable'));");
  await staleError;assert.equal(run('selectedJob'),'newer-run');assert.equal(run('result'),null);
  // Positive → zero → positive: late replies never paint under another group.
  run("let plotReplies=[];api=path=>new Promise(resolve=>plotReplies.push({path,resolve}));result={job:newerJob,summaryHash:'c'.repeat(64),records:[{initial_primary_id:2,event_id:2,zero_ge:false,readout:{trace:{},peak_time_ns:1000,peak_V:1}},{initial_primary_id:0,event_id:0,zero_ge:true,readout:{trace:{},peak_time_ns:1000,peak_V:1}}],traces:[]};$('event').value='2';showEvent();");
  get('event').value='0';run('showEvent();');get('event').value='2';run('showEvent();');
  assert.match(run('plotReplies[1].path'),/primary=0&group=none/);assert.match(run('plotReplies[2].path'),/primary=2&group=0/);
  run("const plotReply=(id,group)=>({kind:'saved_focus_projection_v1',name:newerJob.name,configuration_sha256:newerJob.configuration_sha256,primary_id:id,group_id:group,summary_sha256:'c'.repeat(64),sidecar_manifest_sha256:null,sidecar_data_sha256:null,panels:['Charge','Current','Preamp','Shaper'].map(title=>({title,time_ns:[0,2,1000],values:[0,-0,-1],full_end_ns:1000,focus_end_ns:12,peak:{t:1000,v:1},note:'Original saved points'})),notes:['Bounded display samples; current belongs to original intervals.']});plotReplies[2].resolve(plotReply(2,0));");
  await Promise.resolve();await Promise.resolve();assert.equal(get('plots').children.filter(n=>n.tagName==='figure').length,4);
  run('plotReplies[1].resolve(plotReply(0,null));plotReplies[0].resolve(plotReply(2,0));');
  await Promise.resolve();await Promise.resolve();assert.equal(get('plots').children.filter(n=>n.tagName==='figure').length,4);
  assert.match(get('event-identity').textContent,/Initial primary 2/);
  get('event').value='0';run('showEvent();plotReplies[3].resolve(plotReply(0,null));');
  await Promise.resolve();await Promise.resolve();assert.equal(get('plots').children.filter(n=>n.tagName==='figure').length,4);assert.match(get('event-identity').textContent,/known zero input/);
  run("showGroup();plotReplies[4].resolve(plotReply(0,0));");await Promise.resolve();await Promise.resolve();assert.match(get('plots').children[0].textContent,/identities differ/);
  run("showGroup();showRun(savedJob);plotReplies[5].resolve(plotReply(0,null));");await Promise.resolve();await Promise.resolve();assert.equal(get('plots').children.length,0);
  // Slow saved pages cannot replace a newer batch or reopen another selected run.
  run("let pageReplies=[];api=path=>new Promise(resolve=>pageReplies.push({path,resolve}));");
  const openingBatch=run('openBatchResult(batchJob)');
  assert.match(get('analysis-selection').textContent,/batch-saved · no primary selected/);assert.equal(get('group').children.length,0);assert.equal(get('saved-artifacts').children.length,0);
  get('batch-index').value='1';get('page-offset').value='0';const newerPage=run('loadBatchPage()');
  run('pageReplies[1].resolve(batchFixture(1,0));');await newerPage;
  assert.equal(get('event').value,'10000');assert.match(get('page-status').textContent,/Batch 1/);
  assert.match(get('analysis-selection').textContent,/batch 1.*global initial ID 10000.*local initial ID 0/);
  run('pageReplies[0].resolve(batchFixture(0,0));');await openingBatch;
  assert.equal(get('event').value,'10000');assert.equal(run('result.page.batch_index'),1);
  assert.match(get('analysis-filter').textContent,/evtid = 0 in batch 1/);assert.doesNotMatch(get('analysis-filter').textContent,/in batch 0/);
  const stalePage=run('loadBatchPage()');run('showRun(savedJob);pageReplies[2].resolve(batchFixture(1,0));');await stalePage;
  assert.equal(run('result'),null);assert.match(get('selected').textContent,/saved-sap-gamma/);
  assert.equal(get('analysis-selection').textContent,'No saved primary selected.');assert.equal(get('saved-artifacts').children.length,0);
  // Four saved panels use exact selected charge and analog samples only.
  run(`const successfulPage=batchFixture(2,0);successfulPage.records[0].pulse_groups[0].readout={readout_end_ns:1000,peak_time_ns:1000,peak_V:1};successfulPage.traces=[{global_initial_id:20000,group_id:0}];showRun(batchJob);result={job:batchJob,page:successfulPage,records:flatBatchRecords(successfulPage),traces:successfulPage.traces,summaryHash:'f'.repeat(64)};$('event').value='20000';showEvent(1);`);
  assert.match(run('pageReplies[3].path'),/batch=2&primary=20000&group=0/);
  run(`pageReplies[3].resolve({kind:'local_batch_waveform_v1',name:batchJob.name,configuration_sha256:batchJob.configuration_sha256,batch_index:2,batch_sha256:'e'.repeat(64),response_summary_sha256:'f'.repeat(64),ionisation_energy_eV:2.95,charge_input:{time_since_origin_ns:Array.from({length:501},(_,i)=>i*2),induced_equivalent_energy_keV:[0,-.001,...Array.from({length:499},(_,i)=>-.001-(i+1)*.002/499)]},record:{global_initial_id:20000,group_id:0,origin_time_ns:500000,trace:{time_ns:[0,2,1000],current_nA:[0,-.2,-.1],current_bin_start_ns:[0,0,998],current_bin_end_ns:[0,2,1000],preamp_V:[0,-.5,-1],shaped_V:[0,.5,1]}}});`);
  await Promise.resolve();await Promise.resolve();assert.equal(get('plots').children.filter(n=>n.tagName==='figure').length,4);
  assert.match(get('event-identity').textContent,/Initial primary 20000/);
  // Poll responses arriving out of order never restore obsolete job status.
  run("let pollReplies=[];api=path=>new Promise(resolve=>pollReplies.push({path,resolve}));");
  const oldPoll=run('poll()'),newPoll=run('poll()');
  run("pollReplies[2].resolve({busy:false,jobs:[]});pollReplies[3].resolve({jobs:[]});");await newPoll;
  run("pollReplies[0].resolve({busy:true,jobs:[]});pollReplies[1].resolve({jobs:[]});");await oldPoll;
  assert.equal(run('active'),false);
  // Both option-building paths preserve census/default, then the chosen primary,
  // group and focus when the same saved run is reopened with hints.
  run(`const hintJob={...savedJob,name:'primary-hints-saved'};const hintFocusRequests=[];
  artifact=async(name,file)=>{if(name!==hintJob.name)throw Error('Hint fixture run differs');if(file==='response/run.json')return {json:async()=>({source_id:hintJob.selection.source,artifacts:{'summary.html':'c'.repeat(64)}})};if(file==='COMPLETE.json')return {json:async()=>({configuration_sha256:hintJob.configuration_sha256,artifacts:{'response/summary.html':{sha256:'c'.repeat(64)}}})};if(file==='response/scalars.jsonl')return {text:async()=>hintRows.map(r=>JSON.stringify(r)).join('\\n')};if(file==='response/traces.jsonl')return {text:async()=>hintTraces.map(r=>JSON.stringify(r)).join('\\n')};throw Error('Unexpected hint artifact');};
  api=async path=>{hintFocusRequests.push(path);throw Error('Synthetic saved waveform intentionally unavailable');};`);
  await run('openResult(hintJob)');
  assert.deepEqual(get('event').children.map(o=>o.value),[...hintLabels.keys()].filter(id=>!['12','2'].includes(id)));
  for(const option of get('event').children)assert.equal(option.textContent,hintLabels.get(option.value));
  assert.equal(get('event').value,'5');assert.equal(get('group').value,'1');
  assert.equal(run('JSON.stringify([result.records,result.traces])'),run('hintBefore'));
  get('event').value='14';get('event').onchange();get('group').value='2';get('group').onchange();
  assert.match(get('analysis-selection').textContent,/initial primary ID 14.*pulse group 1/);
  const hintSelectedRecord=get('event-record').textContent;get('event').focus();
  await run('openResult(hintJob)');
  assert.equal(get('event').value,'14');assert.equal(get('group').value,'2');
  assert.equal(fixtureDocument.activeElement,get('event'));assert.equal(get('event-record').textContent,hintSelectedRecord);
  assert.equal(get('event').children.find(o=>o.value==='14').textContent,'14 · 2 groups · mixed readout');
  assert.equal(run('JSON.stringify([result.records,result.traces])'),run('hintBefore'));
  assert.ok(JSON.parse(run('JSON.stringify(hintFocusRequests)')).every(path=>/workflow-file\/focus\?/.test(path)));
  run(`const hintPage=batchFixture(1,9998,2);hintPage.records[0].primary={record_kind:'decay',event_id:9998,pulse_count:0,deposited_energy_keV:0,zero_deposit:true};hintPage.records[0].pulse_groups=[];const hintPageBefore=JSON.stringify(hintPage),hintPageRequests=[];
  api=async path=>{hintPageRequests.push(path);return JSON.parse(hintPageBefore);};`);
  // Use the existing page controls at a local/global end-of-batch boundary.
  run(`showRun(batchJob);result={job:batchJob,page:null,records:[],traces:[]};$('batch-index').value='1';$('page-offset').value='9998';`);
  await run('loadBatchPage()');
  assert.deepEqual(get('event').children.map(o=>({value:o.value,label:o.textContent})),[{value:'19998',label:'19998 · zero deposition'},{value:'19999',label:'19999 · 1 group · native failure'}]);
  get('event').value='19999';get('event').onchange();get('group').value='1';get('group').onchange();get('event').focus();
  const hintBoundaryRecord=get('event-record').textContent;
  await run('openBatchResult(batchJob)');
  assert.equal(get('batch-index').value,'1');assert.equal(get('page-offset').value,'9998');assert.equal(get('event').value,'19999');assert.equal(get('group').value,'1');
  assert.equal(fixtureDocument.activeElement,get('event'));assert.equal(get('event-record').textContent,hintBoundaryRecord);
  assert.match(get('analysis-selection').textContent,/batch 1.*global initial ID 19999.*local initial ID 9999.*pulse group 0/);
  assert.match(get('analysis-filter').textContent,/evtid = 9999 in batch 1.*global_initial_id = 19999/);
  assert.equal(run('JSON.stringify(result.page)'),run('hintPageBefore'));
  assert.ok(JSON.parse(run('JSON.stringify(hintPageRequests)')).every(path=>/workflow\/events\?.*batch=1&offset=9998&limit=100/.test(path)));
  // Saved PSD1 features remain lazy, tied to exact global/group identities and
  // source/profile/bundle hashes. Invalid/capped candidates are separate from
  // canonical null features; signed values, zeros and the census stay intact.
  assert.match(html,/<details id="feature-panel" hidden>\s*<summary>Saved waveform features and deposition topology<\/summary>/);
  assert.match(html,/existing verified export; opening it verifies saved data without starting a simulation or export/);
  run(`const featureJob={...batchJob,name:'feature-saved',configuration_sha256:'a'.repeat(64)};
    const featureRows=[{record_kind:'decay',global_initial_id:371,event_id:121,batch_index:1,local_initial_id:121,pulse_count:1,deposited_energy_keV:4},
      {record_kind:'pulse',global_initial_id:371,event_id:121,batch_index:1,local_initial_id:121,group_id:0,origin_time_ns:42,deposited_energy_keV:4,final_induced_keV:-.003,readout:{accepted:true,reconstructed_energy_keV:3.9}},
      {record_kind:'decay',global_initial_id:372,event_id:122,batch_index:1,local_initial_id:122,pulse_count:0,deposited_energy_keV:0,zero_deposit:true}];
    const featureRowsBefore=JSON.stringify(featureRows),featureRequests=[];
    const featureGroup={global_initial_id:371,event_id:121,batch_index:1,local_initial_id:121,group_id:0,origin_time_ns:42,truth_Edep_keV:4,Erec_keV:3.9,selection:{valid:false,reasons:['native_step_limit','incomplete_endpoint']},features:{A_nA:null,A_over_E_nA_per_keV:null,charge_rise_10_90_ns:null},observed:{signed_filtered_current_peak_nA:-.003,native_signed_current_at_peak_nA:-.003,peak_time_since_origin_ns:12,signed_charge_change_keV:-.004,t10_ns:null,t90_ns:null,charge_rise_10_90_ns:null,sample_count:5001,flags:['nonpositive_signed_observed_span']},deposits:[{raw_row_index:7,energy_keV:4,position_mm:[1,2,3]}],endpoints:[{raw_row_index:7,endpoint:{step_limit_reached:true}}],saved_scalar:{transport_flags:{step_limits:1},readout:{accepted:true,reconstructed_energy_keV:3.9}},raw_row_indices:[7],topology:{cluster_count:2,nominal_threshold_mm:1,proxy_label:'multi_point_cluster_proxy',limitation:'Spatial step positions are a proxy only.',sensitivity:[{threshold_mm:.5,cluster_count:3},{threshold_mm:1,cluster_count:2},{threshold_mm:2,cluster_count:1}]}};
    const featureZero={global_initial_id:372,event_id:122,batch_index:1,local_initial_id:122,truth_Edep_keV:0,Erec_keV:null,pulse_groups:[],selection:{valid:false,reasons:['zero_deposit']}};
    function featureReply(id=371,group=0,record=featureGroup){return {kind:'local_saved_psd_features_v1',name:featureJob.name,configuration_sha256:featureJob.configuration_sha256,primary_id:id,group_id:group,available:true,profile_sha256:'b'.repeat(64),bundle_sha256:'c'.repeat(64),profile:{kind:'saved_waveform_psd_profile_v1',schema_version:1,name:'signed-current-10ns-observed-charge-v1',polarity:1,current_filter:{width_ns:10},analysis_window_ns:[0,10000]},record,counts:{primaries:500,pulse_groups:4,selected_groups:0},provenance:{profile_sha256:'b'.repeat(64),run_ref:'.local/runs/feature-saved'}};}
    api=async path=>{featureRequests.push(path);return featureReply();};
    $('feature-panel').open=false;showRun(featureJob);result={job:featureJob,records:featureRows,traces:[]};$('event').value='371';showEvent(1);`);
  assert.equal(run('featureRequests.length'),0);
  get('feature-panel').hidden=false;get('feature-panel').open=true;await run('loadFeatures()');
  assert.match(run('featureRequests[0]'),/workflow\/features\?name=feature-saved&primary=371&group=0$/);
  assert.match(get('feature-status').textContent,/primary 371 · group 0.*selection invalid/);
  const featureText=n=>String(n.textContent||'')+' '+n.children.map(featureText).join(' ');
  assert.match(featureText(get('feature-content')),/native_step_limit · incomplete_endpoint/);
  assert.match(featureText(get('feature-content')),/Provisional observed signed waveform measurements/);
  assert.match(featureText(get('feature-content')),/A\/E · nA\/keV Unavailable/);
  assert.match(featureText(get('feature-content')),/Filtered current peak · declared polarity · nA -0\.003/);
  assert.match(featureText(get('feature-content')),/0\.5 mm → 3 clusters · 1 mm → 2 clusters · 2 mm → 1 clusters/);
  assert.match(featureText(get('feature-content')),/position_mm.*1,.*2,.*3/s);
  assert.match(featureText(get('feature-content')),/not physical single-site\/multi-site truth/);
  assert.match(featureText(get('feature-content')),/analysis 0…10000 ns since group origin/);
  assert.equal(run('JSON.stringify(featureRows)'),run('featureRowsBefore'));
  assert.equal(get('event').value,'371');assert.equal(get('group').value,'1');
  run(`api=async path=>{featureRequests.push(path);return featureReply(372,null,featureZero);};$('event').value='372';showEvent();`);
  await Promise.resolve();await Promise.resolve();
  assert.match(run('featureRequests.at(-1)'),/primary=372$/);assert.doesNotMatch(run('featureRequests.at(-1)'),/group=/);
  assert.match(featureText(get('feature-content')),/zero_deposit.*Truth Edep · keV 0.*Saved calibrated Erec · keV Unavailable/s);
  assert.match(featureText(get('feature-content')),/no saved pulse group/);
  assert.doesNotMatch(featureText(get('feature-content')),/Filtered current peak · declared polarity/);
  run(`api=async()=>({kind:'local_saved_psd_features_v1',name:featureJob.name,configuration_sha256:featureJob.configuration_sha256,primary_id:372,group_id:null,available:false,profile_sha256:null,bundle_sha256:null,note:'Saved features are unavailable. No calculation runs.'});`);
  await run('loadFeatures()');assert.equal(get('feature-content').children.length,0);
  assert.equal(get('feature-status').textContent,'Saved features are unavailable. No calculation runs.');
  assert.equal(get('feature-panel').hidden,true);
  get('feature-panel').hidden=false;get('feature-panel').open=true;
  // A genuine native failure retains null observations, never a zero current.
  run(`const failedFeature={...featureGroup,selection:{valid:false,reasons:['native_transport_failed','readout_unavailable','full_signal_unavailable']},Erec_keV:null,observed:null};api=async()=>featureReply(371,0,failedFeature);$('event').value='371';showEvent(1);`);
  await Promise.resolve();await Promise.resolve();
  assert.match(featureText(get('feature-content')),/native_transport_failed.*readout_unavailable.*full_signal_unavailable/);
  assert.match(featureText(get('feature-content')),/Filtered current peak · declared polarity · nA Unavailable/);
  assert.doesNotMatch(featureText(get('feature-content')),/Filtered current peak · declared polarity · nA 0/);
  for(const mutation of ["primary_id:121","group_id:1","configuration_sha256:'d'.repeat(64)","profile_sha256:'d'.repeat(64)","bundle_sha256:'d'.repeat(64)"]){
    assert.throws(()=>run(`featureIdentity({...featureReply(),${mutation}},featureSelection())`),/differ|changed/);
  }
  for(const mutation of ["global_initial_id:121","event_id:371","batch_index:0","local_initial_id:371","origin_time_ns:43"]){
    assert.throws(()=>run(`featureIdentity(featureReply(371,0,{...featureGroup,${mutation}}),featureSelection())`),/differ/);
  }
  assert.throws(()=>run('featureIdentity(featureReply(371,0,{...featureGroup,features:{...featureGroup.features,A_nA:0}}),featureSelection())'),/Invalid saved selection/);
  // Polarity-oriented A candidates and their original signed filtered value
  // have different labels; a -1 profile never silently rectifies the signal.
  run(`const inverseReply=featureReply(371,0,{...featureGroup,observed:{...featureGroup.observed,signed_filtered_current_peak_nA:.003,native_signed_current_at_peak_nA:-.003,declared_polarity:-1}});inverseReply.profile={...inverseReply.profile,polarity:-1};$('feature-content').replaceChildren();renderFeatures(inverseReply,featureSelection());`);
  assert.match(featureText(get('feature-content')),/Filtered current peak · declared polarity · nA 0\.003/);
  assert.match(featureText(get('feature-content')),/Filtered current at peak · original sign · nA -0\.003/);
  assert.match(featureText(get('feature-content')),/signed polarity -1/);
  // An old group response cannot replace a newer zero-primary response, a
  // different run, or a panel that the student closed while GET was pending.
  get('feature-panel').hidden=false;get('feature-panel').open=true;
  run(`let featurePending=[];api=path=>new Promise(resolve=>featurePending.push({path,resolve}));`);
  const oldFeature=run('loadFeatures()');
  get('event').value='372';run('showEvent();featurePending[1].resolve(featureReply(372,null,featureZero));');
  await Promise.resolve();await Promise.resolve();
  run('featurePending[0].resolve(featureReply());');await oldFeature;
  assert.match(get('feature-status').textContent,/Saved primary 372 · primary summary/);
  const closedFeature=run('loadFeatures()');get('feature-panel').open=false;get('feature-panel').ontoggle();
  run('featurePending[2].resolve(featureReply(372,null,featureZero));');await closedFeature;
  assert.equal(get('feature-content').children.length,0);
  get('feature-panel').hidden=false;get('feature-panel').open=true;const anotherRunFeature=run('loadFeatures()');
  run('showRun(savedJob);featurePending[3].resolve(featureReply(372,null,featureZero));');await anotherRunFeature;
  assert.equal(get('feature-content').children.length,0);assert.equal(run('result'),null);
  get('feature-panel').open=false;get('feature-panel').ontoggle();
  // PSD2 is an additive saved-only lane: no export action, original signed
  // voltages and source-invalid energies stay distinct from observations.
  assert.match(html,/<details id="acquisition-panel" hidden>\s*<summary>Saved synthetic waveform acquisition<\/summary>/);
  assert.doesNotMatch(html,/id="(?:export|run|download)-acquisition"/);
  run(`const acquisitionProfile={kind:'synthetic_waveform_acquisition_profile_v1',schema_version:1,name:'synthetic-preamp-fixture',sampling_rate_Hz:1e8,adc:{bits:14,minimum_V:-.1,maximum_V:.1},record_window_ns:[-10,10],trigger:{kind:'external_group_origin',offset_ns:0,prehistory:'isolated_reset_zero_before_group_origin'},bandwidth:{kind:'causal_single_pole_lowpass',cutoff_Hz:1e7},noise:{kind:'postfilter_sampled_iid_gaussian_voltage',rms_V:0,root_seed_uint64:'20261014'},measurement_polarity:-1,calibration:{kind:'independent_delta_charge_injection',energy_keV:500}};
    const acquisitionTrace={time_since_origin_ns:[-10,0,10],signed_preamp_V:[0,-.003,-.001],bandwidth_limited_preamp_V:[0,-.002,-.001],noise_V:[0,0,0],noisy_voltage_V:[0,-.002,-.001],adc_code:[8192,8028,8110],adc_center_V:[0,-.002,-.001]};
    const acquisitionGroup={...featureGroup,acquisition:{status:'provisional',selection:{valid:false,reasons:['source_feature_invalid','native_step_limit','incomplete_endpoint']},flags:{record_truncates_native_window:true,adc_lower_clipped:false},acquisition_energy_keV:null,observed:{provisional:true,acquisition_energy_keV:4.1,peak_adc_excursion_V:.002,peak_time_since_origin_ns:0,baseline_adc_center_V:0},trace:acquisitionTrace,uncertainty:{quantization_excursion_bound_keV:.01,single_sample_noise_sigma_energy_keV:0,simultaneous_noise_confidence:.99,simultaneous_noise_bound_keV:0,peak_noise_winner_bias_possible:false,conditional_on_no_clipping:true,physical_energy_resolution:false},metadata:{native_time_step_ns:2,native_window_end_ns:20,input_sample_count:11,input_final_charge_keV:-.004,trigger_origin_time_ns:42,derived_noise_seed_uint64:'26092631',measurement_polarity:-1,calibration_id:1}}};
    const acquisitionZero={...featureZero,acquisition_energy_keV:null,acquisition_selection:{valid:false,reasons:['zero_deposit']}};
    function acquisitionReply(id=371,group=0,record=acquisitionGroup){return {kind:'local_saved_waveform_acquisition_v1',name:featureJob.name,configuration_sha256:featureJob.configuration_sha256,primary_id:id,group_id:group,available:true,profile_sha256:'e'.repeat(64),bundle_sha256:'f'.repeat(64),source_features_manifest_sha256:'c'.repeat(64),source_profile_sha256:'b'.repeat(64),profile:acquisitionProfile,record,calibrations:[{batch_index:1,calibration:{method:'independent_delta_charge_injection',energy_keV:500,volts_per_keV:.00001,quantization_half_lsb_energy_keV:.6}}],counts:{primaries:500,pulse_groups:4,selected_groups:0},provenance:{profile_sha256:'e'.repeat(64),run_ref:'.local/runs/feature-saved',source_features_ref:'.local/psd-features/'+featureJob.configuration_sha256+'/bundle',source_features_manifest_sha256:'c'.repeat(64),source_profile_sha256:'b'.repeat(64)}};}
    const acquisitionRequests=[];api=async path=>{acquisitionRequests.push(path);return acquisitionReply();};
    $('acquisition-panel').open=false;showRun(featureJob);result={job:featureJob,records:featureRows,traces:[]};$('event').value='371';showEvent(1);`);
  assert.equal(run('acquisitionRequests.length'),0);
  get('acquisition-panel').hidden=false;get('acquisition-panel').open=true;await run('loadAcquisition()');
  assert.match(run('acquisitionRequests[0]'),/workflow\/acquisition\?name=feature-saved&primary=371&group=0$/);
  assert.match(get('acquisition-status').textContent,/primary 371 · group 0.*selection invalid/);
  assert.match(featureText(get('acquisition-content')),/Original peak-ADC Erec · keV 3.9.*Waveform acquisition energy · keV Unavailable/s);
  assert.match(featureText(get('acquisition-content')),/Provisional observed acquisition measurements/);
  assert.match(featureText(get('acquisition-content')),/Observed candidate energy · keV 4.1/);
  assert.match(featureText(get('acquisition-content')),/numerical bounds, not physical energy resolution/);
  assert.match(featureText(get('acquisition-content')),/100 MHz sampling \(10 ns\).*bipolar ADC -0.1…0.1 V, 14 bits/);
  assert.match(featureText(get('acquisition-content')),/isolated reset-zero prehistory.*causal single-pole low-pass.*10 MHz/s);
  assert.match(featureText(get('acquisition-content')),/Gaussian voltage noise RMS 0 V.*root seed 20261014/);
  assert.match(featureText(get('acquisition-content')),/Independent 500 keV charge injection.*truth Edep never sets gain/);
  assert.match(featureText(get('acquisition-content')),/ADC center voltage retains the original preamp sign/);
  const acquiredFigure=get('acquisition-content').children.find(n=>n.tagName==='figure');
  const acquiredSvg=acquiredFigure.children.find(n=>n.tagName==='svg');
  assert.ok(acquiredSvg.children.filter(n=>n.tagName==='path'&&n['data-series']).every(n=>!n.d.includes('NaN')));
  assert.ok(acquiredSvg.children.some(n=>n.tagName==='text'&&n.textContent==='-10.0'));
  assert.equal(run('JSON.stringify(featureRows)'),run('featureRowsBefore'));
  assert.equal(get('event').value,'371');assert.equal(get('group').value,'1');
  for(const mutation of ["primary_id:121","group_id:1","configuration_sha256:'d'.repeat(64)","profile_sha256:'d'.repeat(64)","bundle_sha256:'d'.repeat(64)","source_features_manifest_sha256:'d'.repeat(64)","source_profile_sha256:'d'.repeat(64)"]){
    assert.throws(()=>run(`acquisitionIdentity({...acquisitionReply(),${mutation}},featureSelection())`),/differ|changed/);
  }
  for(const mutation of ["global_initial_id:121","event_id:371","batch_index:0","local_initial_id:371","origin_time_ns:43"]){
    assert.throws(()=>run(`acquisitionIdentity(acquisitionReply(371,0,{...acquisitionGroup,${mutation}}),featureSelection())`),/differ/);
  }
  assert.throws(()=>run(`acquisitionIdentity(acquisitionReply(371,0,{...acquisitionGroup,acquisition:{...acquisitionGroup.acquisition,acquisition_energy_keV:0}}),featureSelection())`),/Invalid saved acquisition/);
  assert.throws(()=>run(`acquisitionIdentity(acquisitionReply(371,0,{...acquisitionGroup,acquisition:{...acquisitionGroup.acquisition,selection:{valid:true,reasons:[]}}}),featureSelection())`),/Invalid saved acquisition/);
  assert.throws(()=>run(`acquisitionIdentity(acquisitionReply(371,0,{...acquisitionGroup,acquisition:{...acquisitionGroup.acquisition,trace:{...acquisitionTrace,adc_code:[0,-1,2]}}}),featureSelection())`),/ADC code/);
  assert.throws(()=>run(`acquisitionIdentity(acquisitionReply(371,0,{...acquisitionGroup,acquisition:{...acquisitionGroup.acquisition,trace:{...acquisitionTrace,time_since_origin_ns:[-10,0,9]}}}),featureSelection())`),/sample/);
  run(`api=async path=>{acquisitionRequests.push(path);return acquisitionReply(372,null,acquisitionZero);};$('event').value='372';showEvent();`);
  await Promise.resolve();await Promise.resolve();
  assert.match(run('acquisitionRequests.at(-1)'),/primary=372$/);assert.doesNotMatch(run('acquisitionRequests.at(-1)'),/group=/);
  assert.match(featureText(get('acquisition-content')),/zero_deposit.*Truth Edep · keV 0.*Waveform acquisition energy · keV Unavailable/s);
  assert.match(featureText(get('acquisition-content')),/No acquisition waveform is fabricated/);
  assert.equal(get('acquisition-content').children.filter(n=>n.tagName==='figure').length,0);
  run(`const failedAcquisition={...acquisitionGroup,Erec_keV:null,acquisition:{...acquisitionGroup.acquisition,status:'unavailable',trace:null,observed:null,selection:{valid:false,reasons:['native_transport_failed']}}};api=async()=>acquisitionReply(371,0,failedAcquisition);$('event').value='371';showEvent(1);`);
  await Promise.resolve();await Promise.resolve();
  assert.match(featureText(get('acquisition-content')),/native_transport_failed.*Original peak-ADC Erec · keV Unavailable.*Waveform acquisition energy · keV Unavailable/s);
  assert.match(featureText(get('acquisition-content')),/Unknown samples and energies remain null/);
  assert.equal(get('acquisition-content').children.filter(n=>n.tagName==='figure').length,0);
  run(`api=async()=>({kind:'local_saved_waveform_acquisition_v1',name:featureJob.name,configuration_sha256:featureJob.configuration_sha256,primary_id:371,group_id:0,available:false,profile_sha256:null,bundle_sha256:null,source_features_manifest_sha256:null,source_profile_sha256:null,note:'Saved acquisition unavailable; no export starts.'});`);
  await run('loadAcquisition()');assert.equal(get('acquisition-content').children.length,0);
  assert.equal(get('acquisition-status').textContent,'Saved acquisition unavailable; no export starts.');
  get('acquisition-panel').hidden=false;get('acquisition-panel').open=true;
  run(`let acquisitionPending=[];api=path=>new Promise(resolve=>acquisitionPending.push({path,resolve}));`);
  const staleAcquisition=run('loadAcquisition()');
  get('event').value='372';run('showEvent();acquisitionPending[1].resolve(acquisitionReply(372,null,acquisitionZero));');
  await Promise.resolve();await Promise.resolve();
  run('acquisitionPending[0].resolve(acquisitionReply());');await staleAcquisition;
  assert.match(get('acquisition-status').textContent,/Saved primary 372 · primary summary/);
  const closedAcquisition=run('loadAcquisition()');get('acquisition-panel').open=false;get('acquisition-panel').ontoggle();
  run('acquisitionPending[2].resolve(acquisitionReply(372,null,acquisitionZero));');await closedAcquisition;
  assert.equal(get('acquisition-content').children.length,0);
  get('acquisition-panel').hidden=false;get('acquisition-panel').open=true;const differentRunAcquisition=run('loadAcquisition()');
  run('showRun(savedJob);acquisitionPending[3].resolve(acquisitionReply(372,null,acquisitionZero));');await differentRunAcquisition;
  assert.equal(get('acquisition-content').children.length,0);assert.equal(run('result'),null);
  get('acquisition-panel').open=false;get('acquisition-panel').ontoggle();
  console.log('Browser saved PSD1 lazy eligibility/null/sign/topology/hash/selection/stale-response contracts, full-census hints and saved refresh/focus, source-angle/legacy Gamma, exact counts, checked/saved pose, batch Stop/Resume selection, paged boundary IDs/null/signs, stale Check/report/page/poll/focus, four saved plots and recovery contracts passed.');
  run(`const sparseJobP2={name:'sparse-page',configuration_sha256:'9'.repeat(64)};const sparsePageP2={kind:'local_batch_event_page_v1',name:sparseJobP2.name,configuration_sha256:sparseJobP2.configuration_sha256,batch_index:1,offset:0,limit:100,batch_sha256:'8'.repeat(64),batch_offset:100,batch_primary_count:100,pagination_kind:'stored_nonzero_events_v1',available_record_count:2,nonzero_record_count:2,efficiency_denominator:100,counts:{initial_primaries:100,zero_deposit_primaries:98},next_offset:null,traces:[],records:[24,52].map(id=>({batch_index:1,local_initial_id:id,global_initial_id:100+id,primary:{zero_deposit:false},truth:{steps:[{energy_keV:1}]},pulse_groups:[]}))};`);
  assert.equal(run('pageIdentity(sparsePageP2,sparseJobP2,1,0).records[0].global_initial_id'),124);
  assert.throws(()=>run('pageIdentity({...sparsePageP2,efficiency_denominator:2},sparseJobP2,1,0)'),/denominator/);
  assert.throws(()=>run('pageIdentity({...sparsePageP2,records:[...sparsePageP2.records].reverse()},sparseJobP2,1,0)'),/identity/);
  assert.throws(()=>run('pageIdentity({...sparsePageP2,records:sparsePageP2.records.map(r=>({...r,primary:{zero_deposit:true}}))},sparseJobP2,1,0)'),/identity/);
  assert.equal(run('pageIdentity({...sparsePageP2,available_record_count:0,nonzero_record_count:0,counts:{initial_primaries:100,zero_deposit_primaries:100},records:[]},sparseJobP2,1,0).records.length'),0);
  console.log('P2 nonzero original-ID gaps, full initial denominator, zero exclusion, out-of-order refusal and all-zero empty pages passed.');
  console.log('Saved PSD2 read-only lazy profile/source/bundle/global/group identity, signed full samples, null invalid/zero/failure energies and stale closed/run/selection guards passed.');
  // P3 availability uses presence hints only; opening a panel still uses the
  // existing exact bundle verifier. No empty panel or old async result survives.
  assert.ok(html.indexOf('id="plots"')<html.indexOf('<h3>Saved stage files</h3>'));
  assert.ok(html.indexOf('<h3>Saved stage files</h3>')<html.indexOf('id="feature-panel"'));
  assert.match(html,/<details id="spectrum-panel" hidden>/);
  run(`resultOptionsRequest=originalResultOptionsRequest;
    const optionJob={...batchJob,name:'result-options-saved',selection:{...batchJob.selection,primary_count:100}};
    const optionsReply=(job=optionJob,flags={})=>({kind:'local_saved_result_options_v1',name:job.name,configuration_sha256:job.configuration_sha256,feature_export_present:false,acquisition_export_present:false,spectrum_file:'results/histograms.json',spectrum_scope:'full_run',...flags});
    showRun(optionJob);result={job:optionJob,records:[],traces:[]};
    const optionPaths=[];api=async path=>{optionPaths.push(path);return optionsReply(optionJob,{feature_export_present:true});};`);
  await run('loadResultOptions(result)');
  assert.deepEqual(JSON.parse(run('JSON.stringify(optionPaths)')),['/api/workflow/result-options?name=result-options-saved']);
  assert.equal(get('feature-panel').hidden,false);assert.equal(get('feature-panel').open,false);
  assert.equal(get('acquisition-panel').hidden,true);assert.equal(get('spectrum-panel').hidden,false);
  assert.equal(get('spectrum-content').children.length,0);
  for(const mutation of ["name:'other'","configuration_sha256:'0'.repeat(64)","feature_export_present:1","spectrum_file:'../histograms.json'","spectrum_scope:'selected_batch'","spectrum_file:null"]){
    assert.throws(()=>run(`resultOptionsIdentity(optionsReply(optionJob,{${mutation}}),optionJob)`),/identities differ/);
  }
  run(`const spectrumCounts={initial_primaries:100,zero_deposit_primaries:97,nonzero_primaries:3,groups:3,accepted:2,native_failed_groups:0,readout_rejected:1,saturated:0};
    const histogramRow=(stage,bin,count)=>({stage,bin,count,lower_keV:bin===-1?null:-1000+5*bin,upper_keV:bin===1000?null:-1000+5*(bin+1)});
    const spectrumHistogram={width_keV:5,normalization_denominators:spectrumCounts,bins:[histogramRow('deposited_per_decay',-1,1),histogramRow('deposited_per_decay',200,97),histogramRow('deposited_per_decay',1000,2),histogramRow('accepted_peak_ADC',-1,1),histogramRow('accepted_peak_ADC',212,1)]};
    const histogramBefore=JSON.stringify(spectrumHistogram),spectrumFiles=[];artifact=async(name,file)=>{spectrumFiles.push({name,file});return {json:async()=>spectrumHistogram};};`);
  get('spectrum-panel').open=true;await run('loadSpectrum()');
  assert.deepEqual(JSON.parse(run('JSON.stringify(spectrumFiles)')),[{name:'result-options-saved',file:'results/histograms.json'}]);
  assert.match(get('spectrum-status').textContent,/Full saved run.*100 initial primaries \(efficiency denominator\).*97 zero-deposit.*3 nonzero-deposit.*3 pulse groups.*2 accepted/);
  const spectrumText=featureText(get('spectrum-content'));
  assert.match(spectrumText,/Truth deposited energy Edep.*Readout equivalent energy/s);
  assert.match(spectrumText,/underflow.*1.*overflow.*2.*not selected: 0 of 100 initial primaries/s);
  assert.match(spectrumText,/not selected: 1 of 3 pulse groups/);
  assert.match(spectrumText,/Native failed groups: 0.*readout rejected: 1.*saturated: 0/);
  const spectrumFigures=descendants(get('spectrum-content')).filter(n=>n.tagName==='figure');
  assert.equal(spectrumFigures.length,2);
  for(const figure of spectrumFigures){const svg=figure.children.find(n=>n.tagName==='svg'),curve=svg.children.find(n=>n['data-series']);assert.ok(svg.children.some(n=>n.tagName==='text'&&n.textContent==='-1000'));assert.ok(svg.children.some(n=>n.tagName==='text'&&n.textContent==='4000'));assert.ok(!curve.d.includes('NaN'));assert.equal((curve.d.match(/H/g)||[]).length,1000);assert.ok(curve.d.includes('V167H'));}
  assert.equal(run('JSON.stringify(spectrumHistogram)'),run('histogramBefore'));
  assert.throws(()=>run('histogramData({...spectrumHistogram,normalization_denominators:{...spectrumCounts,initial_primaries:3}},100)'),/census/);
  assert.throws(()=>run('histogramData({...spectrumHistogram,bins:[...spectrumHistogram.bins,spectrumHistogram.bins[0]]},100)'),/repeated/);
  assert.throws(()=>run('histogramData({...spectrumHistogram,bins:spectrumHistogram.bins.map(r=>({...r,lower_keV:0}))},100)'),/bins/);
  assert.throws(()=>run('histogramData({...spectrumHistogram,normalization_denominators:{...spectrumCounts,accepted:3}},100)'),/totals/);
  assert.equal(run('histogramData({...spectrumHistogram,normalization_denominators:{...spectrumCounts,nonzero_primaries:undefined}},100).series[1].notSelected'),1);
  // Batch fallback reads a complete sealed-batch histogram, never the page rows.
  run(`const fallbackFile='batches/b0000000001/response/histograms.json';result.page={batch_index:1,batch_primary_count:100,batch_sha256:'8'.repeat(64),records:[{global_initial_id:124}],artifacts:[{file:fallbackFile,bytes:10,sha256:'9'.repeat(64)}]};
    api=async()=>optionsReply(optionJob,{spectrum_file:null,spectrum_scope:null});`);
  await run('loadResultOptions(result)');get('spectrum-panel').open=true;await run('loadSpectrum()');
  assert.match(get('spectrum-status').textContent,/Selected sealed batch 1.*100 initial primaries/);
  assert.doesNotMatch(get('spectrum-status').textContent,/Full saved run/);
  assert.equal(run('spectrumFiles.at(-1).file'),run('fallbackFile'));
  run(`$('plots').replaceChildren(node('p','Existing four native plots remain usable'));api=async()=>{throw Error('Route unavailable');};`);
  await run('loadResultOptions(result)');
  assert.equal(get('feature-panel').hidden,true);assert.equal(get('acquisition-panel').hidden,true);
  assert.equal(get('spectrum-content').children.length,0);assert.equal(run('result.spectrum.scope'),'selected_batch');
  assert.match(get('result-options-status').textContent,/Reopen Control to retry/);
  assert.equal(get('plots').children[0].textContent,'Existing four native plots remain usable');
  run(`api=async()=>optionsReply(optionJob,{name:'wrong-run'});`);await run('loadResultOptions(result)');
  assert.equal(get('spectrum-panel').hidden,true);assert.equal(get('spectrum-content').children.length,0);
  run(`const optionPending=[];api=()=>new Promise(resolve=>optionPending.push(resolve));`);
  const oldOptions=run('loadResultOptions(result)'),newOptions=run('loadResultOptions(result)');
  run('optionPending[1](optionsReply());');await newOptions;
  run('optionPending[0](optionsReply(optionJob,{feature_export_present:true,acquisition_export_present:true}));');await oldOptions;
  assert.equal(get('feature-panel').hidden,true);assert.equal(get('acquisition-panel').hidden,true);
  run(`const spectrumPending=[];artifact=()=>new Promise(resolve=>spectrumPending.push(resolve));`);
  get('spectrum-panel').open=true;const oldSpectrum=run('loadSpectrum()');
  get('spectrum-panel').open=false;get('spectrum-panel').ontoggle();run('spectrumPending[0]({json:async()=>spectrumHistogram});');await oldSpectrum;
  assert.equal(get('spectrum-content').children.length,0);
  get('spectrum-panel').open=true;const runSpectrum=run('loadSpectrum()');
  run('showRun(savedJob);spectrumPending[1]({json:async()=>spectrumHistogram});');await runSpectrum;
  assert.equal(get('spectrum-panel').hidden,true);assert.equal(get('feature-panel').hidden,true);assert.equal(get('acquisition-panel').hidden,true);
  assert.equal(get('spectrum-content').children.length,0);
  const runOptions=run(`result={job:savedJob,records:[],traces:[]};loadResultOptions(result)`);
  run('showRun(optionJob);optionPending[2](optionsReply(savedJob,{feature_export_present:true}));');await runOptions;
  assert.equal(get('feature-panel').hidden,true);assert.equal(get('result-options-status').textContent,'');
  console.log('P3 visible stage files/optional hashes, sparse-ledger census copy, lazy availability, full-run/sealed-batch raw signed-domain spectra, under/overflow/not-selected accounting and closed/run/stale/error guards passed.');
  // The single-run Gamma endpoint receives the actual energy/anchor, imports
  // retain that identity, and a changed input cannot revive an earlier Check.
  run(`busy=false;active=false;api=()=>new Promise(()=>{});`);
  get('detector').value='SAP22';get('source').value='mono_gamma_662_axis_v1';run('sourceChanged();');
  get('gamma-energy-keV').value='1000';get('pose').value='nominal';get('name').value='gamma-options';run('invalidate();');
  run(`const gammaCalls=[];let gammaCheckResolve;
    api=(path,body)=>{gammaCalls.push({path,body});if(path==='/api/workflow/check')return new Promise(resolve=>gammaCheckResolve=resolve);return new Promise(()=>{});};
    const checkedGammaReply=()=>({check_id:'checked-1000-gamma',resolved:{selection:config(),source_position_global_mm:gammaMarker.position_global_mm,gamma_source_configuration:{...gammaMarker,energy_keV:config().gamma_energy_keV,source_pose:config().pose}}});`);
  const gammaCheck=run("$('check').onclick()");
  assert.equal(run('gammaCalls.at(-1).path'),'/api/workflow/check');
  assert.equal(run('gammaCalls.at(-1).body.config.gamma_energy_keV'),1000);assert.equal(run('gammaCalls.at(-1).body.config.pose'),'nominal');
  run('gammaCheckResolve(checkedGammaReply());');await gammaCheck;
  assert.equal(get('start').disabled,false);assert.match(get('source-pose-preview').textContent,/1000 keV · nominal anchor/);
  const frozenCheckedGamma=run('JSON.stringify(checked.resolved.selection)');
  get('gamma-energy-keV').value='1200';run('invalidate();');assert.equal(run('checked'),null);assert.equal(get('start').disabled,false);
  run(`const gammaImport=JSON.parse(${JSON.stringify(frozenCheckedGamma)});$('import').files=[{size:100,text:async()=>JSON.stringify(gammaImport)}];`);
  await run("$('import').onchange()");
  assert.equal(get('gamma-energy-keV').value,'1000');assert.equal(get('pose').value,'nominal');assert.equal(run('config().gamma_energy_keV'),1000);assert.equal(run('checked'),null);
  run(`const legacyGammaImport={...gammaImport};delete legacyGammaImport.gamma_energy_keV;$('import').files=[{size:100,text:async()=>JSON.stringify(legacyGammaImport)}];`);
  await run("$('import').onchange()");assert.equal(get('gamma-energy-keV').value,'662');assert.equal(run('config().gamma_energy_keV'),662);assert.equal(get('pose').value,'nominal');
  const staleGammaCheck=run("$('check').onclick()");run('const obsoleteGammaReply=checkedGammaReply();');
  get('gamma-energy-keV').value='1000';run('invalidate();gammaCheckResolve(obsoleteGammaReply);');await staleGammaCheck;
  assert.equal(run('checked'),null);assert.equal(get('start').disabled,false);assert.match(get('notice').textContent,/Selection changed while Check was pending/);
  // Sparse gamma native cases preserve original IDs, full count context, and
  // failed/null signals. Historical zero cases are excluded only from browsing.
  run(`const sparseGammaReport={cases:[{initial_primary_id:3,event_id:31,zero_ge:false,status:'native_failed',truth_ge_edep_keV:4,final_induced_keV:null,readout:null},{initial_primary_id:17,event_id:170,zero_ge:false,status:'native_completed',truth_ge_edep_keV:15,final_induced_keV:-14,readout:{accepted:false,reconstructed_energy_keV:null}}],counts:{initial_primaries:20,zero_deposit_primaries:18,nonzero_primaries:2},artifacts:{'summary.html':'c'.repeat(64)}};
    artifact=async(name,file)=>({json:async()=>file==='response/run.json'?sparseGammaReport:{configuration_sha256:changedGammaJob.configuration_sha256,artifacts:{'response/summary.html':{sha256:'c'.repeat(64)}}}});
    resultOptionsRequest=async job=>({kind:'local_saved_result_options_v1',name:job.name,configuration_sha256:job.configuration_sha256,feature_export_present:false,acquisition_export_present:false,spectrum_file:null,spectrum_scope:null});`);
  await run('openResult(changedGammaJob)');
  assert.deepEqual(get('event').children.map(o=>o.value),['3','17']);assert.equal(run('result.report.counts.initial_primaries'),20);
  assert.match(get('result-heading').textContent,/1000 keV.*20 original primaries/);assert.match(get('plots').children[0].textContent,/No saved waveform/);
  assert.equal(run('result.records[0].readout'),null);assert.equal(get('result-data').children[0].children[1].children[0].textContent,'Unavailable');
  assert.deepEqual(JSON.parse(run('JSON.stringify(selectablePrimaryIds([{initial_primary_id:0,event_id:0,zero_ge:true},...sparseGammaReport.cases]))')),[3,17]);
  console.log('Gamma Check/import/changed-Check identity and sparse native original IDs/counts/failure nulls passed.');
  // GeGI selects its own cryostat and finite source contract. Saved multichannel
  // results use their original IDs; channel failure never invents a zero trace.
  run(`catalog.cryostats.push({id:'gegi_cryostat_v1',label:'GeGI cryostat',available:true});
    catalog.sources.push({id:'gegi_mono_gamma_v1',label:'GeGI monoenergetic gamma',available:true});
    catalog.detectors=catalog.detectors.filter(d=>d.id!=='GeGI_3D');
    catalog.detectors.push({id:'GeGI_3D',label:'GeGI',available:true,workflow_kind:'local_gegi_workflow_v1',assemblies:['gegi_cryostat_v1'],sources:['gegi_mono_gamma_v1'],model:{contacts:[],assumptions:[]}});
    busy=false;active=false;$('cryostat').value='lbnl_modular_nominal_v1';$('detector').value='GeGI_3D';detectorChanged();`);
  assert.equal(run('executableSelection()'),false);assert.equal(get('start').disabled,true);assert.equal(get('cryostat').disabled,false);
  get('cryostat').value='gegi_cryostat_v1';run('cryostatChanged();');
  assert.equal(get('detector').value,'GeGI_3D');assert.equal(get('pose').value,'custom');assert.equal(get('count').value,'100');assert.equal(get('seed').value,'26101701');
  assert.equal(run('batchSelection()'),false);assert.equal(get('gegi-source-controls').hidden,false);
  run(`for(const [axis,value]of [['x','0'],['y','10'],['z','100']])$('gegi-source-'+axis).value=value;
    $('threads').value='1';$('name').value='gegi-dom';$('gamma-energy-keV').value='662';
    for(const key of catalog.electronics_keys)$('setting-'+key).value=key==='peak_policy'?'signed_input_positive_peak':key.startsWith('peak_gate_')?'':'1';
    $('use-peak-gate').checked=false;
    const gegiSubmitted=config();const gegiRoutes=[];api=async(path,data)=>{gegiRoutes.push(path);return {kind:'local_gegi_workflow_v1',status:'checked_configuration',check_id:'gegi-check',resolved:{selection:data.config},configuration_sha256:'e'.repeat(64)}};`);
  await run("$('check').onclick()");
  assert.deepEqual(JSON.parse(run('JSON.stringify(gegiRoutes)')),['/api/workflow/check-gegi']);
  assert.equal(run('checked.check_id'),'gegi-check');assert.equal(get('start').disabled,false);
  assert.deepEqual(JSON.parse(run('JSON.stringify(config().source_position_mm)')),[0,10,100]);
  assert.equal(run('importedConfig(gegiSubmitted).primary_count'),100);
  assert.throws(()=>run("importedConfig({...gegiSubmitted,cryostat:'lbnl_modular_nominal_v1'})"),/imported GeGI setup/);
  assert.throws(()=>run("importedConfig({...gegiSubmitted,primary_count:10001})"),/imported GeGI setup/);
  assert.throws(()=>run("importedConfig({...gegiSubmitted,source_position_mm:[0,'1',100]})"),/imported GeGI setup/);
  assert.throws(()=>run("importedConfig({...gegiSubmitted,gamma_energy_keV:10001})"),/imported GeGI setup/);
  assert.throws(()=>run("importedConfig({...gegiSubmitted,source:'cs137_point_decay_v1'})"),/imported GeGI setup/);
  assert.throws(()=>run("importedConfig({...gegiSubmitted,source:'co60_point_decay_v1'})"),/imported GeGI setup/);
  run(`const gegiJob={name:'gegi-dom',workflow_kind:'local_gegi_workflow_v1',status:'completed',configuration_sha256:'e'.repeat(64),selection:gegiSubmitted,stages:{}};
    const gegiSaved={kind:'gegi_multichannel_results_v1',name:'gegi-dom',configuration_sha256:'e'.repeat(64),counts:{initial_primaries:100,zero_deposit_primaries:99,nonzero_primaries:1,native_failed_groups:0},channels:Array.from({length:34},(_,i)=>({id:i+1,name:'strip '+(i+1),family:i<17?'X':'Y',potential_V:i<17?-879:0,wiring_factor:i<17?1:-1})),events:[{event_id:37,truth_edep_keV:20,status:'native_completed',channels:[{contact_id:1,reconstructed_energy_keV:19.5,trace:{time_ns:[0,2],charge_fC:[0,-.01],current_nA:[0,-5],preamp_V:[0,-.001],shaped_V:[0,.001]}},{contact_id:2,reconstructed_energy_keV:null,trace:null,rejection_reason:'native failure'}],sites:[]}],imaging:{method:'Signal-derived backprojection',azimuth_deg:[-180,0,180],elevation_deg:[-90,90],values:[[0,1,0],[0,0,0]],cones:[{event_id:37,opening_angle_deg:45}],accepted_events:1,rejected_events:0,ambiguous_events:0,limitations:['Sparse acceptance data.']},limitations:['Engineering model.']};
    gegiSaved.events[0].channels=gegiSaved.channels.map(meta=>gegiSaved.events[0].channels.find(c=>c.contact_id===meta.id)||{contact_id:meta.id,reconstructed_energy_keV:null,trace:null});
    const gegiRequests=[];
    function gegiFixtureReply(data,path){
      gegiRequests.push(path);const q=new URLSearchParams(path.split('?')[1]);
      const binding={name:data.name,configuration_sha256:data.configuration_sha256,saved_derivative_name:data.saved_derivative_name??null,results_sha256:data.saved_derivative_name?'d'.repeat(64):'a'.repeat(64)};
      if(path.startsWith('/api/workflow/gegi-summary?'))return{kind:'gegi_multichannel_summary_v1',...binding,counts:data.counts,channels:data.channels,limitations:data.limitations,reconstruction_algorithm:data.reconstruction_algorithm,event_index:data.events.map(e=>({event_id:e.event_id,status:e.status,truth_edep_keV:e.truth_edep_keV})),imaging_available:!!data.imaging};
      if(q.get('results_sha256')!==binding.results_sha256)throw Error('Fixture expected the opened result hash.');
      if(path.startsWith('/api/workflow/gegi-event?'))return{kind:'gegi_multichannel_event_v1',...binding,event_id:Number(q.get('event')),event:data.events.find(e=>e.event_id===Number(q.get('event')))};
      if(path.startsWith('/api/workflow/gegi-imaging?'))return{kind:'gegi_multichannel_imaging_v1',...binding,imaging:data.imaging};
      throw Error('Unexpected GeGI request '+path);
    }
    api=async path=>gegiFixtureReply(gegiSaved,path);`);
  await run('openResult(gegiJob)');
  assert.equal(get('result').hidden,true);assert.equal(get('gegi-result').hidden,false);
  assert.deepEqual(get('gegi-event').children.map(n=>n.value),['37']);assert.equal(get('gegi-channel').children.length,34);
  assert.equal(get('gegi-plots').children.length,4);assert.match(get('gegi-counts').textContent,/100 initial.*99 zero-deposit.*1 stored nonzero/);
  assert.match(get('gegi-event-summary').textContent,/19.5 keV.*X and Y energies are not added/);
  assert.match(get('gegi-event-filter').textContent,/evtid = 37.*event_id = 37.*contact_id = 1/);
  assert.match(get('gegi-truth-record').textContent,/evaluation only.*not used to select/);
  assert.deepEqual(JSON.parse(run('JSON.stringify(gegiRequests.map(p=>p.split("?")[0]))')),['/api/workflow/gegi-summary','/api/workflow/gegi-event']);
  assert.equal(run('Object.hasOwn(gegiResult.data,"events")'),false);assert.equal(run('Object.hasOwn(gegiResult.data,"imaging")'),false);
  assert.equal(run('gegiResult.event.channels.length'),34);assert.equal(run('gegiResult.imaging'),null);
  const sameEventRequests=run('gegiRequests.length');
  get('gegi-channel').value='2';run('showGeGIEvent();');
  assert.equal(get('gegi-plots').children.length,1);assert.match(get('gegi-plots').children[0].textContent,/Failed quantities remain unknown/);
  assert.equal(run('gegiRequests.length'),sameEventRequests);
  get('gegi-imaging-panel').open=true;await run('showGeGIImaging();');assert.equal(get('gegi-imaging').children[0].children.filter(n=>n.tagName==='rect').length,6);
  assert.equal(run('gegiRequests.filter(p=>p.startsWith("/api/workflow/gegi-imaging?")).length'),1);
  assert.match(get('gegi-cones').textContent,/opening_angle_deg/);
  // Shared journey receives signal records only. Truth deposits/known source
  // coordinates stay outside its candidate-selection interface.
  run(`const savedGeGIBefore=JSON.stringify(gegiSaved);let journeyMounts=[],journeyDestroys=0;
    globalThis.GeGISignalJourney={mount:(element,payload,settings)=>{journeyMounts.push({element,payload,settings});return {destroy:()=>journeyDestroys++};}};
    $('gegi-channel').value='1';showGeGIEvent();`);
  assert.equal(get('gegi-plots').hidden,true);assert.equal(get('gegi-channel-control').hidden,true);
  assert.equal(run("journeyMounts[0].payload.groups['Selected saved event'].representative.channel_metadata.length"),34);
  assert.equal(run("journeyMounts[0].payload.groups['Selected saved event'].representative.event_id"),37);
  assert.equal(run("journeyMounts[0].payload.groups['Selected saved event'].initial_primary_denominator"),100);
  for(const key of ['truth_edep_keV','steps','sites','source_position_mm','selection'])assert.equal(run(`Object.hasOwn(journeyMounts[0].payload.groups['Selected saved event'].representative,'${key}')`),false);
  run('journeyMounts[0].settings.onChannelChange(2)');assert.equal(get('gegi-channel').value,'2');assert.equal(run('journeyMounts.length'),1);
  assert.match(get('gegi-event-record').textContent,/"reconstructed_energy_keV": null/);
  assert.equal(run('JSON.stringify(gegiSaved)'),run('savedGeGIBefore'));
  run('delete globalThis.GeGISignalJourney;showGeGIEvent();');assert.equal(run('journeyDestroys'),1);
  assert.equal(get('gegi-plots').hidden,false);
  run(`gegiJob.stages={geometry:{artifacts:{'geometry.gdml':{bytes:12,sha256:'1'.repeat(64)}}},radiation:{artifacts:{'truth.lh5':{bytes:34,sha256:'2'.repeat(64)}}},event_ledger:{artifacts:{'events.jsonl':{bytes:56,sha256:'3'.repeat(64)},'manifest.json':{bytes:78,sha256:'4'.repeat(64)}}},response:{artifacts:{'results.json':{bytes:90,sha256:'5'.repeat(64)},'depth-calibration.json':{bytes:12,sha256:'6'.repeat(64)},'events/37.json':{bytes:34,sha256:'7'.repeat(64)},'events/37-signals.csv':{bytes:56,sha256:'8'.repeat(64)},'events/999.json':{bytes:78,sha256:'9'.repeat(64)}}}};gegiSavedFiles(gegiJob);gegiEventFiles(gegiResult,gegiSaved.events[0]);`);
  const gegiFiles=descendants(get('gegi-files')).filter(n=>n.tagName==='button').map(n=>n.textContent);
  assert.ok(gegiFiles.includes('Download transport/truth.lh5'));assert.ok(gegiFiles.includes('Download transport/stream/events.jsonl'));assert.ok(gegiFiles.includes('Download response/depth-calibration.json'));
  run("gegiJob.stages.response.artifacts['run.json']={bytes:99,sha256:'a'.repeat(64)};gegiSavedFiles(gegiJob);");
  const rootRunButton=descendants(get('gegi-files')).find(n=>n.tagName==='button'&&n.textContent==='Download run.json');
  assert.match(rootRunButton.parentElement.children[1].textContent,/Exact saved run file/);
  const responseRunButton=descendants(get('gegi-files')).find(n=>n.tagName==='button'&&n.textContent==='Download response/run.json');
  assert.match(responseRunButton.parentElement.children[1].textContent,/99 bytes/);
  assert.ok(responseRunButton.parentElement.children[1].textContent.includes('a'.repeat(64)));
  assert.ok(gegiFiles.every(label=>!label.includes('response/events/')));
  const selectedNativeFiles=descendants(get('gegi-event-files')).filter(n=>n.tagName==='button').map(n=>n.textContent);
  assert.deepEqual(selectedNativeFiles,['Download response/events/37.json','Download response/events/37-signals.csv']);
  assert.ok(descendants(get('gegi-event-files')).some(n=>n.textContent.includes('8'.repeat(64))));
  assert.throws(()=>run("gegiIdentity(gegiFixtureReply({...gegiSaved,configuration_sha256:'f'.repeat(64)},'/api/workflow/gegi-summary?name=gegi-dom'),gegiJob)"),/identities differ/);
  assert.throws(()=>run("gegiIdentity(gegiFixtureReply({...gegiSaved,events:[{event_id:0,truth_edep_keV:0,channels:[]}]},'/api/workflow/gegi-summary?name=gegi-dom'),gegiJob)"),/nonzero event census/);
  run("gegiSaved.events.push({event_id:49,truth_edep_keV:7,status:'native_failed',channels:null});gegiSaved.counts.nonzero_primaries=2;gegiSaved.counts.zero_deposit_primaries=98;gegiSaved.counts.native_failed_groups=1;");
  await run('openResult(gegiJob)');get('gegi-event').value='49';await run('loadGeGIEvent();');
  assert.match(get('gegi-event-summary').textContent,/primary 49.*native_failed.*Unavailable/);
  assert.match(get('gegi-plots').children[0].textContent,/Failed quantities remain unknown/);
  assert.match(get('gegi-event-record').textContent,/"channel": null/);
  assert.throws(()=>run("gegiEventIdentity(gegiFixtureReply({...gegiSaved,events:[{event_id:49,truth_edep_keV:7,status:'native_completed',channels:null}]},'/api/workflow/gegi-event?name=gegi-dom&event=49&results_sha256='+('a'.repeat(64))),gegiResult,49)"),/nonzero event census/);
  // Exercise the actual reusable component through the student adapter as well
  // as the isolated mount contract above. The fixture is display data only.
  vm.runInContext(fs.readFileSync(__dirname+'/gegi_signal_journey.js','utf8'),context);
  run(`const componentFixture=JSON.parse(JSON.stringify(gegiSaved));
    const componentEvent=componentFixture.events[0];componentEvent.status='completed';
    componentEvent.channels=componentFixture.channels.map(meta=>componentEvent.channels.find(c=>c.contact_id===meta.id)||{contact_id:meta.id,accepted:false,reconstructed_energy_keV:null,trace:null});
    const componentSites=[{position_mm:[0,0,0],energy_keV:100,x_contact:1,y_contact:18,ctd_ns:0,method:'independent_test_calibration'},{position_mm:[0,0,10],energy_keV:562,x_contact:2,y_contact:19,ctd_ns:10,method:'independent_test_calibration'}];
    componentEvent.reconstruction={event_id:37,status:'accepted',sites:componentSites,paired_site_hypotheses:[{pairing_index:0,sites:componentSites,valid_order_count:1}],cones:[{event_id:37,vertex_mm:[0,0,0],axis:[0,0,-1],half_angle_deg:Math.acos(1-510.99895069*(1/562-1/662))*180/Math.PI,scatter_energy_keV:100,absorbed_energy_keV:562,site_separation_mm:10,weight:1,order:[0,1],pairing_index:0}]};
    api=async path=>gegiFixtureReply(componentFixture,path);`);
  await run('openResult(gegiJob)');get('gegi-event').value='37';get('gegi-channel').value='1';await run('loadGeGIEvent();');
  const journeyNodes=()=>descendants(get('gegi-journey'));
  assert.ok(journeyNodes().some(n=>n.tagName==='select'&&n.children.length===34));
  assert.equal(journeyNodes().filter(n=>n.tagName==='polyline').length,4);
  const journeyStep=number=>journeyNodes().find(n=>n.tagName==='button'&&n.textContent.startsWith(number+' ·'));
  journeyStep(2).click();assert.ok(journeyNodes().some(n=>n.textContent==='Reconstructed x, y, z (mm)'));
  journeyStep(3).click();assert.ok(journeyNodes().some(n=>n.tagName==='svg'&&n['aria-label']?.startsWith('Rotatable')));
  assert.ok(journeyNodes().filter(n=>n.tagName==='input'&&n.type==='range').length>=3);
  journeyStep(4).click();assert.ok(journeyNodes().some(n=>n.tagName==='svg'&&n['aria-label']==='Illustrative direction density'));
  assert.ok(journeyNodes().some(n=>n.textContent.includes('separate saved-run direction map')));
  get('gegi-event').value='49';await run('loadGeGIEvent();');journeyStep(4).click();
  assert.equal(journeyNodes().filter(n=>n.tagName==='svg').length,0);
  assert.ok(journeyNodes().some(n=>n.textContent.includes('No event map is fabricated')));
  run("showRun({...changedGammaJob,name:'returned-lbnl'});");assert.equal(get('gegi-result').hidden,true);
  assert.equal(get('gegi-journey').children.length,0);
  console.log('GeGI cryostat/source admission, exact saved IDs/channels, null failure traces and imaging projection passed.');
  run(`const standaloneV3Fixture=JSON.parse(JSON.stringify(componentFixture));
    standaloneV3Fixture.reconstruction_algorithm={kind:'gegi_standalone_saved_reconstruction_v3'};
    for(const event of standaloneV3Fixture.events)event.reconstruction={kind:'gegi_saved_signal_hypotheses_v3',status:'unidentifiable',reason:'independent_waveform_templates_unavailable',hypotheses:[],candidates:[],cones:[],paired_site_hypotheses:[]};
    standaloneV3Fixture.imaging={method:'gegi_standalone_saved_reconstruction_v3',status:'unsupported_independent_waveform_templates',accepted_events:0,rejected_events:2,ambiguous_events:0,conditional_candidate_groups:0,validated_recovered_groups:0,cones:[],azimuth_deg:[],elevation_deg:[],values:null,limitations:[]};
    api=async path=>gegiFixtureReply(standaloneV3Fixture,path);`);
  await run('openResult(gegiJob)');get('gegi-imaging-panel').open=true;await run('showGeGIImaging();');
  assert.match(get('gegi-limitations').textContent,/Shared signed-waveform.*require compatible independent/);
  assert.match(get('gegi-event-summary').textContent,/Reconstruction: independent waveform templates unavailable/);
  assert.match(get('gegi-imaging-status').textContent,/0 groups with conditional imaging candidates.*0 validated recovered groups.*Pulse energy remains available/);
  assert.equal(descendants(get('gegi-imaging')).filter(n=>n.tagName==='svg').length,0);
  assert.ok(get('gegi-imaging').children.some(n=>n.textContent.includes('No source map is created')));
  run(`standaloneV3Fixture.events[0].reconstruction.signal_use={spectroscopy:{accepted:true,energy_keV:150},conditional_candidate_count:0,guard:{collecting_ids:[17]},adjacent_strip_pairs:[[4,5]]};$('gegi-event').value=String(standaloneV3Fixture.events[0].event_id);showGeGIEvent();`);
  assert.match(get('gegi-event-summary').textContent,/Pulse-group energy: 150 keV.*including collecting guards.*no supported candidate.*Guard collection.*Adjacent strips are retained separately/);
  run(`standaloneV3Fixture.events[1].reconstruction.signal_use={spectroscopy:{accepted:false,energy_keV:null,reason:'native_response_incomplete'},conditional_candidate_count:0,guard:{collecting_ids:[]},adjacent_strip_pairs:[]};$('gegi-event').value=String(standaloneV3Fixture.events[1].event_id);`);await run('loadGeGIEvent();');
  assert.match(get('gegi-event-summary').textContent,/Pulse-group energy: unavailable.*native response incomplete/);
  assert.doesNotMatch(get('gegi-event-summary').textContent,/Pulse-group energy: 0/);
  console.log('New standalone shared-waveform unsupported-calibration status preserves signals and presents no fabricated depth or source image.');
  // New saved-store processing uses a separate protected shared-data action.
  // Its counters are not accepted as a promise of recovered/validated events.
  run(`busy=active=false;const savedStoreCalls=[];
    const savedStoreInventory={kind:'gegi_saved_options_v1',campaigns:[{id:'a'.repeat(64),label:'Imported sealed campaign'}],calibrations:[{id:'b'.repeat(64),label:'Saved independent templates'}],jobs:[]};
    let savedStoreState={name:'derived',campaign_id:'a'.repeat(64),calibration_id:'',status:'running',output_path:'.local/gegi-saved-reconstruction/derived',progress:{chunks:3,counts:{pulse_groups:17,conditional_candidate_groups:2,validated_recovered_groups:0}}};
    api=async(path,data)=>{savedStoreCalls.push({path,data});if(path==='/api/workflow/gegi-saved/options')return savedStoreInventory;if(path==='/api/workflow/state')return{busy:savedStoreState.status==='running',jobs:[]};if(path==='/api/state')return{jobs:[]};if(path.startsWith('/api/workflow/gegi-saved/state?'))return savedStoreState;if(path==='/api/workflow/gegi-saved/reprocess')return savedStoreState;if(path==='/api/workflow/gegi-saved/stop')return{...savedStoreState,status:'stop_requested'};if(path.startsWith('/api/workflow/gegi-saved/file?'))return{kind:'fixture_identity',new_radiation_calls:0};throw Error('Unexpected saved processing route '+path);};`);
  await run('refreshSavedGeGI()');
  assert.equal(get('gegi-saved-campaign').value,'a'.repeat(64));assert.equal(get('gegi-saved-calibration').value,'');
  assert.equal(get('gegi-saved-start').disabled,false);assert.match(get('gegi-saved-status').textContent,/1 completed sealed campaigns/);
  get('gegi-saved-name').value='derived';await run('reprocessSavedGeGI(false)');await run('pollSavedGeGI()');
  const newRequest=JSON.parse(run("JSON.stringify(savedStoreCalls.find(c=>c.path==='/api/workflow/gegi-saved/reprocess').data)"));
  assert.deepEqual(newRequest,{campaign_id:'a'.repeat(64),calibration_id:'',name:'derived',resume:false});
  assert.equal(get('gegi-saved-start').disabled,true);assert.equal(get('gegi-saved-stop').disabled,false);
  assert.match(get('gegi-saved-status').textContent,/3 completed chunks.*17 original pulse groups.*2 conditional candidate groups.*0 validated recovered groups/);
  assert.match(get('gegi-saved-path').textContent,/\.local\/gegi-saved-reconstruction\/derived/);
  await get('gegi-saved-files').children[0].click();assert.match(get('gegi-saved-record').textContent,/fixture_identity.*\n.*new_radiation_calls/s);
  await get('gegi-saved-stop').click();assert.match(get('gegi-saved-status').textContent,/stop requested/);assert.equal(get('gegi-saved-stop').disabled,true);
  run("active=false;savedStoreState={...savedStoreState,status:'stopped_saved_reconstruction'};showSavedGeGI(savedStoreState);");
  get('gegi-saved-name').value='changed-form';get('gegi-saved-campaign').value='another-choice';
  await run('reprocessSavedGeGI(true)');
  const resumeRequest=JSON.parse(run("JSON.stringify(savedStoreCalls.filter(c=>c.path==='/api/workflow/gegi-saved/reprocess').at(-1).data)"));
  assert.deepEqual(resumeRequest,{campaign_id:'a'.repeat(64),calibration_id:'',name:'derived',resume:true});
  assert.ok(JSON.parse(run('JSON.stringify(savedStoreCalls)')).every(c=>c.path.startsWith('/api/workflow/gegi-saved/')||['/api/workflow/state','/api/state'].includes(c.path)));
  // Standalone and campaign inputs share the same panel, request and viewer.
  // The immutable original run supplies every raw/native download context.
  run(`busy=active=false;savedGeGIJob=null;
    const standaloneInput={id:'c'.repeat(64),label:'Completed standalone GeGI run',input_kind:'standalone',source_run_name:gegiJob.name,resume_supported:false,stop_supported:false};
    savedStoreInventory.campaigns.push(standaloneInput);
    const standaloneDerived=JSON.parse(JSON.stringify(standaloneV3Fixture));standaloneDerived.saved_derivative_name='standalone-derived';
    standaloneDerived.events[0].reconstruction.reason='saved_derivative_fixture';
    const unchangedStandalone=JSON.stringify(standaloneV3Fixture),standaloneDownloads=[];
    savedStoreState={name:'standalone-derived',campaign_id:standaloneInput.id,calibration_id:'b'.repeat(64),input_kind:'standalone',source_run_name:gegiJob.name,resume_supported:false,stop_supported:false,capability_note:'Standalone postprocess has no checkpoint or stop boundary.',status:'running',output_path:'.local/gegi-saved-reconstruction/standalone-derived',files:['identity.json']};
    api=async(path,data)=>{savedStoreCalls.push({path,data});if(path==='/api/workflow/gegi-saved/options')return savedStoreInventory;if(path==='/api/workflow/state')return{busy:savedStoreState.status==='running',jobs:[gegiJob]};if(path==='/api/state')return{jobs:[]};if(path.startsWith('/api/workflow/gegi-saved/state?'))return savedStoreState;if(path==='/api/workflow/gegi-saved/reprocess')return savedStoreState;if(['summary','event','imaging'].some(kind=>path.startsWith('/api/workflow/gegi-'+kind+'?')))return gegiFixtureReply(standaloneDerived,path);if(path.startsWith('/api/workflow/gegi-saved/file?'))return{kind:'fixture_identity',new_radiation_calls:0};throw Error('Unexpected standalone route '+path);};
    download=async(name,file)=>standaloneDownloads.push({name,file});`);
  await run('refreshSavedGeGI()');
  assert.equal(get('gegi-saved-campaign').children.length,2);
  assert.match(get('gegi-saved-status').textContent,/1 completed standalone runs, 1 completed sealed campaigns/);
  get('gegi-saved-campaign').value='c'.repeat(64);get('gegi-saved-calibration').value='b'.repeat(64);get('gegi-saved-name').value='standalone-derived';
  await run('reprocessSavedGeGI(false)');await run('pollSavedGeGI()');
  assert.deepEqual(JSON.parse(run("JSON.stringify(savedStoreCalls.filter(c=>c.path==='/api/workflow/gegi-saved/reprocess').at(-1).data)")),{campaign_id:'c'.repeat(64),calibration_id:'b'.repeat(64),name:'standalone-derived',resume:false});
  assert.equal(get('gegi-saved-stop').disabled,true);assert.equal(get('gegi-saved-resume').disabled,true);
  assert.match(get('gegi-saved-status').textContent,/no checkpoint or stop boundary/);
  const unsupportedCalls=run('savedStoreCalls.length');await run('reprocessSavedGeGI(true)');await get('gegi-saved-stop').onclick();
  assert.equal(run('savedStoreCalls.length'),unsupportedCalls);
  run("savedStoreState={...savedStoreState,status:'failed'};active=false;showSavedGeGI(savedStoreState);");
  assert.equal(get('gegi-saved-resume').disabled,true);
  run(`savedStoreState={...savedStoreState,status:'completed_conditional_reconstruction',files:['identity.json','results.json','COMPLETE.json'],summary:{counts:{...standaloneDerived.counts,conditional_candidate_groups:0,validated_recovered_groups:0}}};showSavedGeGI(savedStoreState);`);
  assert.deepEqual(get('gegi-saved-files').children.map(n=>n.textContent),['Open identity.json','Open COMPLETE.json','Open reconstructed results']);
  assert.match(get('gegi-saved-status').textContent,/100 initial primaries.*zero-deposit.*original nonzero primaries.*0 conditional candidate groups.*0 validated recovered groups/);
  assert.doesNotMatch(get('gegi-saved-status').textContent,/completed chunks|original pulse groups/);
  await get('gegi-saved-files').children.at(-1).click();
  assert.equal(run('gegiResult.job.name'),'gegi-dom');assert.equal(run('gegiResult.data.saved_derivative_name'),'standalone-derived');
  assert.match(get('gegi-result-heading').textContent,/gegi-dom.*reconstruction standalone-derived/);
  assert.equal(get('gegi-result').hidden,false);assert.equal(get('result').hidden,true);
  get('gegi-event').value='37';get('gegi-channel').value='1';await run('loadGeGIEvent();');
  assert.match(get('gegi-event-record').textContent,/saved_derivative_fixture/);
  assert.match(get('gegi-event-filter').textContent,/gegi-dom.*reconstruction derivative standalone-derived.*original primary 37/);
  assert.match(get('gegi-limitations').textContent,/Conditional candidates are not validated recovered events/);
  const originalSignal=descendants(get('gegi-event-files')).find(n=>n.tagName==='button'&&n.textContent==='Download response/events/37-signals.csv');
  assert.ok(originalSignal);await originalSignal.click();
  assert.deepEqual(JSON.parse(run('JSON.stringify(standaloneDownloads.at(-1))')),{name:'gegi-dom',file:'response/events/37-signals.csv'});
  assert.equal(run('JSON.stringify(standaloneV3Fixture)'),run('unchangedStandalone'));
  run(`api=async path=>path==='/api/workflow/state'?{jobs:[gegiJob]}:gegiFixtureReply({...standaloneDerived,saved_derivative_name:'different'},path);`);
  await run('openSavedGeGIResult(savedGeGIJob)');assert.match(get('gegi-saved-status').textContent,/derivative identities differ/);
  assert.equal(run('gegiResult'),null);
  for(const fail of [false,true]){
    run(`var finishLateDerivative;api=path=>path==='/api/workflow/state'?Promise.resolve({jobs:[gegiJob]}):path.startsWith('/api/workflow/gegi-summary?')&&path.includes('derivative=')?new Promise((resolve,reject)=>finishLateDerivative=${fail?'reject':'resolve'}):Promise.resolve(gegiFixtureReply(standaloneV3Fixture,path));
      var lateDerivativeOpen=openSavedGeGIResult(savedGeGIJob);`);
    await run('openGeGIResult(gegiJob)');get('gegi-saved-status').textContent='Original run selected';
    run(fail?"finishLateDerivative(Error('Late derived failure'));":"finishLateDerivative(gegiFixtureReply(standaloneDerived,'/api/workflow/gegi-summary?name=gegi-dom&derivative=standalone-derived'));");
    await run('lateDerivativeOpen');
    assert.equal(run('gegiResult.data.saved_derivative_name'),null);
    assert.equal(get('gegi-saved-status').textContent,'Original run selected');
  }
  run(`let rejectStaleDerivative;api=path=>path==='/api/workflow/state'?Promise.resolve({jobs:[gegiJob]}):new Promise((resolve,reject)=>rejectStaleDerivative=reject);
    const staleDerivativeOpen=openSavedGeGIResult(savedGeGIJob);savedGeGIJob={name:'current-other'};$('gegi-saved-status').textContent='Current derivative';rejectStaleDerivative(Error('Obsolete derivative failure'));`);
  await run('staleDerivativeOpen');assert.equal(get('gegi-saved-status').textContent,'Current derivative');
  console.log('Standalone saved GeGI inputs, optional templates, unsupported Stop/Resume, bound derived viewer and original-run signal downloads passed; no science routes.');
  // The compact route contains the complete light census, never other events'
  // waveforms. Only the selected aggregate event is kept, without modification.
  run(`var demandApi=async path=>gegiFixtureReply(new URLSearchParams(path.split('?')[1]).has('derivative')?standaloneDerived:standaloneV3Fixture,path);api=demandApi;gegiRequests.length=0;`);
  await run('openGeGIResult(gegiJob)');
  assert.deepEqual(JSON.parse(run('JSON.stringify(gegiRequests.map(p=>p.split("?")[0]))')),['/api/workflow/gegi-summary','/api/workflow/gegi-event']);
  assert.deepEqual(get('gegi-event').children.map(n=>n.value),['37','49']);
  get('gegi-event').value='37';await get('gegi-event').onchange();
  assert.equal(run('JSON.stringify(gegiResult.event)'),run('JSON.stringify(standaloneV3Fixture.events[0])'));
  const demandChannelCount=run('gegiRequests.length');get('gegi-channel').value='2';get('gegi-channel').onchange();
  assert.equal(run('gegiRequests.length'),demandChannelCount);
  for(const fail of [false,true]){
    run(`var finishDemandEvent;api=path=>path.includes('event=49')?new Promise((resolve,reject)=>finishDemandEvent=${fail?'reject':'resolve'}):demandApi(path);$('gegi-event').value='49';var obsoleteEvent=loadGeGIEvent();`);
    assert.equal(run('gegiResult.event'),null);assert.equal(get('gegi-journey').children.length,0);
    assert.equal(get('gegi-event-record').textContent,'');assert.equal(get('gegi-event-files').children.length,0);
    assert.match(get('gegi-event-summary').textContent,/Loading saved primary 49/);
    get('gegi-event').value='37';await get('gegi-event').onchange();
    const currentEventText=get('gegi-event-summary').textContent;
    run(fail?"finishDemandEvent(Error('Obsolete event error'));":"finishDemandEvent(gegiFixtureReply(standaloneV3Fixture,'/api/workflow/gegi-event?name=gegi-dom&event=49&results_sha256='+('a'.repeat(64))));");
    await run('obsoleteEvent');assert.equal(run('gegiResult.event.event_id'),37);
    assert.equal(get('gegi-event-summary').textContent,currentEventText);
  }
  // A new derivative is a different sealed context even for the same raw run.
  run(`var finishOldRunEvent;api=path=>path.includes('event=49')&&!path.includes('derivative=')?new Promise(resolve=>finishOldRunEvent=resolve):demandApi(path);$('gegi-event').value='49';var oldRunContext=gegiResult;var oldRunEvent=loadGeGIEvent();`);
  await run("openGeGIResult(gegiJob,null,'standalone-derived')");
  assert.equal(run('oldRunContext.event'),null);assert.equal(run('oldRunContext.imaging'),null);
  run("finishOldRunEvent(gegiFixtureReply(standaloneV3Fixture,'/api/workflow/gegi-event?name=gegi-dom&event=49&results_sha256='+('a'.repeat(64))));");await run('oldRunEvent');
  assert.equal(run('gegiResult.data.saved_derivative_name'),'standalone-derived');
  assert.equal(run('gegiResult.data.results_sha256'),'d'.repeat(64));
  assert.ok(run("gegiRequests.filter(p=>p.includes('derivative=standalone-derived')&&p.startsWith('/api/workflow/gegi-event?')).every(p=>p.includes('results_sha256='+('d'.repeat(64))))"));
  for(const [key,value]of [['name','other-run'],['configuration_sha256','f'.repeat(64)],['saved_derivative_name','other-derived'],['results_sha256','f'.repeat(64)]]){
    assert.throws(()=>run(`gegiPartIdentity({...gegiFixtureReply(standaloneDerived,'/api/workflow/gegi-event?name=gegi-dom&derivative=standalone-derived&event=37&results_sha256='+('d'.repeat(64))),${key}:${JSON.stringify(value)}},gegiResult,'gegi_multichannel_event_v1')`),/differs from the opened run/);
  }
  assert.throws(()=>run("gegiEventIdentity({...gegiFixtureReply(standaloneDerived,'/api/workflow/gegi-event?name=gegi-dom&derivative=standalone-derived&event=37&results_sha256='+('d'.repeat(64))),event_id:49},gegiResult,37)"),/census or channel identities/);
  run(`api=async path=>({...await demandApi(path),results_sha256:'f'.repeat(64)});$('gegi-event').value='37';`);await get('gegi-event').onchange();
  assert.equal(run('gegiResult.event'),null);assert.match(get('gegi-event-summary').textContent,/Cannot load saved primary 37.*Reopen the results.*retry/);
  run('api=demandApi');await get('gegi-event').onchange();
  for(const switchRun of [false,true]){
    run(`var finishDemandImage;api=path=>path.startsWith('/api/workflow/gegi-imaging?')?new Promise(resolve=>finishDemandImage=resolve):demandApi(path);$('gegi-imaging-panel').open=true;var obsoleteImage=showGeGIImaging();`);
    assert.equal(run('gegiResult.imaging'),null);assert.match(get('gegi-imaging-status').textContent,/Loading saved run imaging/);
    if(switchRun)await run('openGeGIResult(gegiJob)');else{get('gegi-imaging-panel').open=false;await get('gegi-imaging-panel').ontoggle();}
    const currentImageText=get('gegi-imaging-status').textContent;
    run("finishDemandImage(gegiFixtureReply(standaloneDerived,'/api/workflow/gegi-imaging?name=gegi-dom&derivative=standalone-derived&results_sha256='+('d'.repeat(64))));");await run('obsoleteImage');
    assert.equal(run('gegiResult.imaging'),null);assert.equal(get('gegi-imaging-status').textContent,currentImageText);
  }
  run(`api=async path=>({...await demandApi(path),results_sha256:'f'.repeat(64)});$('gegi-imaging-panel').open=true;`);await get('gegi-imaging-panel').ontoggle();
  assert.equal(run('gegiResult.imaging'),null);assert.match(get('gegi-imaging-status').textContent,/Cannot load saved run imaging.*Close and reopen/);
  run('api=demandApi');await get('gegi-imaging-panel').ontoggle();
  assert.equal(run('JSON.stringify(gegiResult.imaging)'),run('JSON.stringify(standaloneV3Fixture.imaging)'));
  const cachedImageRequests=run('gegiRequests.length');get('gegi-imaging-panel').open=false;await get('gegi-imaging-panel').ontoggle();get('gegi-imaging-panel').open=true;await get('gegi-imaging-panel').ontoggle();
  assert.equal(run('gegiRequests.length'),cachedImageRequests);
  // Digital readout is a separate, lazy selected-event request bound to the same run seal.
  run(`var digitalRequests=[];var digitalPairings=null;var digitalMeta=standaloneDerived.channels.map((c,i)=>({...c,strip_index:i%17+1,guard:i%17===16}));
    var digitalApi=async path=>{
      const q=new URLSearchParams(path.split('?')[1]);
      if(!path.startsWith('/api/workflow/gegi-digital?'))return gegiFixtureReply({...standaloneDerived,channels:digitalMeta},path);
      digitalRequests.push(path);const event_id=Number(q.get('event'));
      const trace={time_ns:[-20,0,20],adc_code:[0,-4,12],fast_V:[0,-.4,.1],slow_V:[0,.02,.2]};
      const digital={status:'available',readout:{status:'completed',profile:{sample_period_ns:20,adc_bits:16},calibration:{pulser_energy_keV:500},noise_seed:null,channels:digitalMeta.map(c=>({contact_id:c.id,slow_energy_keV:200,fast_area_V_ns:-1,fast_signal_keV_equiv:-2,flags:[],trace}))},
        topology:{status:'conditional_single_pixel',energy_keV:200,threshold_keV:5,x_contact_id:11,y_contact_id:24,collecting_contact_ids:[11,24]},
        position:{calibration_reference_energy_keV:500,calibration_source_status:'nominal_transfer',calibration_pair_coverage:'simulated_pair',x:{contact_id:11,strip_center_mm:2,neighbor_contact_ids:[10,12],ratio:-.1,status:'estimated',slot:0,position_mm:1.2},y:{contact_id:24,strip_center_mm:4,ratio:null,status:'uncalibrated_strip',position_mm:null},depth:{cfd_difference_ns:-20,position_mm:0.5,status:'estimated'}}};
      if(digitalPairings){digital.pairs=digitalPairings;digital.position=null;digital.topology={status:'multi_strip',threshold_keV:5,collecting_contact_ids:[11,12,24,26]};
        digital.trigger_energies=[{trigger_time_ns:20,energy_keV:662,x_sum_keV:661.9,y_sum_keV:662.1,flags:[]}];}
      return {kind:'gegi_multichannel_digital_v1',name:gegiJob.name,event_id,configuration_sha256:gegiJob.configuration_sha256,results_sha256:'d'.repeat(64),saved_derivative_name:'standalone-derived',digital:event_id===49?{status:'unavailable',reason:'Native carrier response failed.'}:digital};
    }; api=digitalApi;`);
  await run("openGeGIResult(gegiJob,null,'standalone-derived')");
  assert.equal(run('digitalRequests.length'),0);
  get('gegi-digital-panel').open=true;await get('gegi-digital-panel').ontoggle();
  assert.match(run('digitalRequests[0]'),/derivative=standalone-derived.*event=37/);
  assert.match(get('gegi-digital-status').textContent,/20 ns samples.*16-bit ADC/);
  assert.match(get('gegi-digital-calibration').textContent,/500 keV pulser.*signed fast area/);
  assert.match(get('gegi-digital-position').children[2].textContent,/nominal transfer/);
  assert.match(get('gegi-digital-position').children[3].children[0].textContent,/signed ratio -0.1.*slot 0.*1.2 mm/);
  assert.match(get('gegi-digital-position').children[3].children[1].textContent,/unavailable.*uncalibrated strip/);
  assert.match(get('gegi-digital-position').children[3].children[2].textContent,/Z.*-20 ns.*0.5 mm from detector midplane/);
  assert.equal(get('gegi-digital-strip').value,'11');
  assert.deepEqual(get('gegi-digital-neighbor').children.map(n=>n.value),['10','12']);
  assert.deepEqual(get('gegi-digital-plots').children.map(n=>n.children[0].textContent),['Preamplifier ADC · signed code','Fast shaped signal · V','Slow trapezoid · V']);
  get('gegi-digital-neighbor').value='12';get('gegi-digital-neighbor').onchange();
  assert.match(get('gegi-digital-plots').children[0].children.at(-1).textContent,/strip 11 \(solid\).*strip 12 \(dashed\)/);
  get('gegi-digital-panel').open=false;await get('gegi-digital-panel').ontoggle();get('gegi-digital-panel').open=true;await get('gegi-digital-panel').ontoggle();
  assert.equal(run('digitalRequests.length'),1);
  run(`resetGeGIDigital(); var finishDigital; api=path=>path.startsWith('/api/workflow/gegi-digital?')&&path.includes('event=37')?new Promise(resolve=>finishDigital=resolve):digitalApi(path); var lateDigital=showGeGIDigital();`);
  get('gegi-event').value='49';await get('gegi-event').onchange();
  await run(`finishDigital(digitalApi('/api/workflow/gegi-digital?name=gegi-dom&event=37'));lateDigital`);
  assert.match(get('gegi-digital-status').textContent,/Native carrier response failed/);
  assert.equal(get('gegi-digital-content').hidden,true);assert.equal(get('gegi-digital-plots').children.length,0);
  run(`var pairSite=(x,y,ex,ey,position=null)=>({x_contact_id:x,y_contact_id:y,x_energy_keV:ex,y_energy_keV:ey,energy_compatible:ex===ey,energy_keV:(ex+ey)/2,position_mm:position});
    var pairA={energy_compatible:true,sites:[pairSite(11,24,100,100),pairSite(12,26,562,562)],cones:[],flags:['overlapping_fast_neighborhood'],compton_orders:[{site_index_order:[0,1],kinematically_allowed:true,half_angle_deg:30.38445431389857},{site_index_order:[1,0],kinematically_allowed:false,half_angle_deg:null}]};
    var pairB={energy_compatible:false,sites:[pairSite(11,26,100,562),pairSite(12,24,562,100)],cones:[],flags:['strip_energy_mismatch'],compton_orders:[]};
    digitalPairings={status:'unique_energy_pairing',energy_keV:662,source_line:{energy_keV:660,measured_minus_line_keV:2},compatible_pairing_count:1,compton_order_scope:'Conditional on one fully absorbed photon.',pairings:[pairA,pairB]};
    api=digitalApi;$('gegi-event').value='37';`);
  await get('gegi-event').onchange();
  const pairDisplay=()=>descendants(get('gegi-digital-position')).map(n=>n.textContent);
  assert.equal(get('gegi-digital-content').hidden,false);
  assert.ok(pairDisplay().includes('One energy-compatible pairing.'));
  assert.ok(pairDisplay().includes('Configured photon energy 660 keV · measured X/Y average 662 keV · measured minus configured +2 keV.'));
  assert.ok(pairDisplay().some(text=>text.includes('one fully absorbed photon whose first scatter is on a free electron at rest.')));
  assert.ok(pairDisplay().includes('Site 1 · strip 11 100 keV ↔ strip 24 100 keV · pair energy 100 keV'));
  assert.ok(pairDisplay().includes('20 ns · 662 keV · X sum 661.9 keV · Y sum 662.1 keV'));
  assert.ok(pairDisplay().includes('Site 2 · strip 12 562 keV ↔ strip 26 562 keV · pair energy 562 keV'));
  assert.ok(pairDisplay().includes('Site 1 → Site 2 · allowed by energy model · scatter angle 30.3845°'));
  assert.ok(pairDisplay().includes('Site 2 → Site 1 · excluded by energy model'));
  assert.ok(pairDisplay().includes('Spatial cone unavailable. Both sites need modeled XYZ positions.'));
  assert.equal(pairDisplay().filter(text=>text.includes('Candidate interaction orders from energy')).length,1);
  run(`var digitalXYZ={...pairA,sites:[pairSite(11,24,250,250,[0,0,0]),pairSite(12,26,250,250,[0,0,10])],cones:[{site_index_order:[0,1]},{site_index_order:[1,0]}],compton_orders:[{site_index_order:[0,1],kinematically_allowed:true,half_angle_deg:91.26048858117517},{site_index_order:[1,0],kinematically_allowed:true,half_angle_deg:91.26048858117517}]};
    var oldPair={...digitalXYZ,sites:[pairSite(11,26,250,250),pairSite(12,24,250,250)],cones:[]};delete oldPair.compton_orders;
    renderGeGIDigitalPosition(gegiResult,gegiResult.digital.topology,null,{status:'ambiguous_energy_pairing',pairings:[digitalXYZ,oldPair]});`);
  assert.ok(pairDisplay().includes('Both pairings are energy-compatible.'));
  assert.equal(pairDisplay().filter(text=>text.includes('allowed by energy model · scatter angle 91.2605°')).length,2);
  assert.ok(pairDisplay().includes('2 conditional spatial cones.'));
  assert.ok(pairDisplay().includes('Energy-based interaction orders are unavailable in this record.'));
  assert.equal(pairDisplay().some(text=>text.includes('Configured photon energy')),false);
  console.log('GeGI digital readout: lazy sealed selection, ADC and branch overlays, modeled calibration, energy-only orders, spatial-cone distinction, old records and stale failure clearing passed.');
  run(`var zeroGeGI={...standaloneV3Fixture,counts:{initial_primaries:100,zero_deposit_primaries:100,nonzero_primaries:0,native_failed_groups:0},events:[],imaging:null};api=async path=>gegiFixtureReply(zeroGeGI,path);gegiRequests.length=0;`);
  await run('openGeGIResult(gegiJob)');assert.equal(run('gegiRequests.length'),1);assert.equal(run('gegiResult.event'),null);
  assert.match(get('gegi-counts').textContent,/100 initial.*100 zero-deposit.*0 stored nonzero/);assert.match(get('gegi-event-summary').textContent,/No nonzero deposits/);
  get('gegi-imaging-panel').open=true;await get('gegi-imaging-panel').ontoggle();assert.equal(run('gegiRequests.length'),1);
  assert.match(get('gegi-imaging-status').textContent,/No saved run imaging/);
  assert.throws(()=>run('gegiIdentity(standaloneV3Fixture,gegiJob)'),/summary and selected run identities/);
  assert.throws(()=>run("gegiIdentity({...gegiFixtureReply(standaloneV3Fixture,'/api/workflow/gegi-summary?name=gegi-dom'),events:standaloneV3Fixture.events},gegiJob)"),/summary and selected run identities/);
  console.log('GeGI demand loading: summary + one exact event, no channel refetch, lazy cached imaging, sealed identities, immediate clearing, late event/run/derivative/image guards and all-zero census passed; no bulk fallback.');
  run(`let staleSavedFail;api=()=>new Promise((resolve,reject)=>staleSavedFail=reject);savedGeGIJob={name:'obsolete'};const staleSavedPoll=pollSavedGeGI();savedGeGIJob={name:'current'};++savedGeGIGeneration;$('gegi-saved-status').textContent='Current selection';staleSavedFail(Error('Obsolete failure'));`);
  await run('staleSavedPoll');assert.equal(get('gegi-saved-status').textContent,'Current selection');
  console.log('Saved GeGI sealed-store/optional-bank requests, exact resume identity, bounded counters, protected summaries, Stop and stale-selection guards passed; no science routes.');
  run(`busy=false;active=false;
    const dualFixtureLibraries=[{id:'cs',label:'left',isotope:'Cs-137',source_position_mm:[-40,0,40]},
      {id:'co',label:'right',isotope:'Co-60',source_position_mm:[40,0,40]}];
    const dualFixtureOptions={libraries:dualFixtureLibraries,rejected:[{label:'incomplete',error:'Missing sealed receipt'}],jobs:[]};
    const dualFixtureReport={counts:{initial_parents_in_live_time:4,deposit_groups:2,right_censored_deposit_groups:0,
      native_unavailable_groups:0,prehistory_unqualified_groups:0,qualified_triggers:2,single_pixel_energies:1,additional_multi_strip_energies:1,triggers_without_energy:0},
      sources:[{parents:2,zero_parents:1,deposit_groups:1},{parents:2,zero_parents:1,deposit_groups:1}],
      exposure:{qualified_adc_live_time_ns:40000000,clock_live_time_ns:50000000},
      spectra:{combined:{bin_edges_keV:[0,20,40],counts:[1,1],underflow:0,overflow:0}},
      trigger_profile:{id:'low-energy',coincidence_threshold_keV_per_sample:4,quiet_threshold_keV_per_sample:3,sample_period_ns:20}};
    const dualFixtureJob={name:'changed',status:'completed',sources:dualFixtureLibraries,activities_bq:[18500,74000],trigger_profile:'low-energy',
      output:'.local/gegi-dual-source/changed/report.json',seed:'18446744073709551615',result:dualFixtureReport};
    const dualFixtureCalls=[];
    api=async(path,data)=>{dualFixtureCalls.push([path,data]);if(path.endsWith('/options'))return dualFixtureOptions;
      if(path.endsWith('/start')){const {result,...job}=dualFixtureJob;return {...job,status:'running'};}return dualFixtureJob;};`);
  await get('gegi-dual-refresh').onclick();
  assert.match(get('gegi-dual-source-a').children[1].textContent,/Cs-137.*\[-40, 0, 40\] mm/);
  assert.match(get('gegi-dual-status').textContent,/incomplete.*Missing sealed receipt/);
  assert.equal(get('gegi-dual-start').disabled,true);
  for(const [id,value] of Object.entries({'source-a':'cs','source-b':'co','activity-a':'18500','activity-b':'74000',
    duration:'.05',seed:'18446744073709551615',name:'changed','trigger-profile':'low-energy'}))get('gegi-dual-'+id).value=value;
  get('gegi-dual-source-b').onchange();assert.equal(get('gegi-dual-start').disabled,false);
  await get('gegi-dual-start').onclick();
  assert.equal(get('gegi-dual-job').value,'changed');assert.equal(get('gegi-dual-start').disabled,true);
  assert.deepEqual(JSON.parse(run('JSON.stringify(dualFixtureCalls.at(-1))')),['/api/workflow/gegi-dual/start',{
    source_ids:['cs','co'],activities_bq:[18500,74000],live_time_s:.05,seed:'18446744073709551615',name:'changed',trigger_profile:'low-energy'}]);
  await run("inspectDualJob('changed')");
  const dualContent=descendants(get('gegi-dual-results'));
  assert.ok(dualContent.some(node=>node['aria-label']?.includes('20 keV bin')));
  assert.ok(dualContent.some(node=>node.textContent.includes('2 qualified triggers · 1 single-pixel energies · 1 additional multi-strip energies')));
  assert.ok(dualContent.some(node=>node.textContent.includes('Low-energy trigger · 4 keV-equivalent per 20 ns ADC sample on both faces · Quiet threshold 3')));
  assert.match(get('gegi-dual-receipt').textContent,/18446744073709551615/);
  assert.match(get('gegi-dual-receipt').textContent,/report\.json/);
  run(`showDualJob({...dualFixtureJob,result:{...dualFixtureReport,counts:{...dualFixtureReport.counts,qualified_triggers:null},spectra:null}})`);
  assert.ok(descendants(get('gegi-dual-results')).some(node=>node.textContent.includes('no ADC samples qualified')));
  assert.ok(descendants(get('gegi-dual-results')).every(node=>node.tagName!=='svg'));
  run(`const mapAxes={x_contact_ids:Array.from({length:16},(_,i)=>i+1),y_contact_ids:Array.from({length:16},(_,i)=>i+18)};
    const blankPixels=()=>Array.from({length:16},()=>Array(16).fill(0));
    const pixels=blankPixels();pixels[15][0]=3;pixels[0][15]=1;
    const filledMap={status:'available',reason:null,axes:mapAxes,counts:pixels,
      totals:{qualified_triggers:7,mapped_single_pixel_triggers:4,multi_strip_energy_triggers:2,triggers_without_energy:1,occupied_pixels:2}};
    const archiveJob={...dualFixtureJob,name:'archive',archived_report:true,report_sha256:'8'.repeat(64),trigger_profile:'standard',
      output:'.local/gegi-dual-source/archive/report.json',
      result:{...dualFixtureReport,pixel_map:filledMap,single_pixel_features:{status:'unavailable',reason:'not_captured'},
        trigger_profile:{...dualFixtureReport.trigger_profile,id:'standard',coincidence_threshold_keV_per_sample:5},
        counts:{...dualFixtureReport.counts,qualified_triggers:7,single_pixel_energies:4,
        additional_multi_strip_energies:2,triggers_without_energy:1},
        spectra:{combined:{bin_edges_keV:[0,20,40],counts:[5,1],underflow:0,overflow:0}}}};
    let holdPixel=false,releasePixel;
    api=async path=>{
      dualFixtureCalls.push([path]);
      if(path.endsWith('/options'))return {libraries:[],rejected:[],jobs:[{name:'archive',status:'completed',archived_report:true}]};
      if(!path.includes('/pixel-energy?'))return archiveJob;
      const query=new URLSearchParams(path.split('?')[1]),x=Number(query.get('x')),y=Number(query.get('y'));
      const min=query.has('min_kev')?Number(query.get('min_kev')):null,max=query.has('max_kev')?Number(query.get('max_kev')):null;
      const selected=min===null?4:min===20?1:0;
      const active=blankPixels();
      if(selected)active[15][0]=selected===4?3:1;
      if(selected===4)active[0][15]=1;
      const totals={...filledMap.totals,mapped_single_pixel_triggers:selected,
        single_pixel_triggers_outside_window:4-selected,occupied_pixels:selected===4?2:selected};
      const full=x===1&&y===16?3:x===16&&y===1?1:0;
      const selectedEntries=min===null?full:min===20&&x===1&&y===16?1:0;
      const reply={name:archiveJob.name,report_sha256:archiveJob.report_sha256,
        selection:{min_keV:min,max_keV:max,available_single_pixel_triggers:4,selected_single_pixel_triggers:selected},
        pixel_map:{...filledMap,status:selected?'available':'empty',counts:active,totals},
        pixel_spectrum:x?{x_strip:x,y_strip:y,selected_entries:selectedEntries,spectrum:{bin_edges_keV:[0,20,40],
          counts:full===3?[2,1]:[full,0],entries:full,underflow:0,overflow:0}}:null};
      return holdPixel?new Promise(resolve=>releasePixel=()=>resolve(reply)):reply;
    };`);
  await get('gegi-dual-refresh').onclick();
  assert.match(get('gegi-dual-status').textContent,/0 saved source libraries · 1 saved acquisition/);
  assert.doesNotMatch(get('gegi-dual-status').textContent,/Copy a sealed source chunk/);
  get('gegi-dual-job').value='archive';await get('gegi-dual-job').onchange();
  assert.equal(run('dualFixtureCalls.at(-1)[0]'),'/api/workflow/gegi-dual/state?name=archive');
  const pixelFigure=get('gegi-dual-results').children.at(-1),scroll=pixelFigure.children.find(node=>node.className==='dual-pixel-scroll');
  assert.match(pixelFigure.children[1].textContent,/4 of 7 qualified triggers mapped · 2 of 256 pixels hit/);
  assert.equal(scroll.tabIndex,0);
  assert.equal(scroll.role,'region');
  const [pixelHeader,pixelBody]=scroll.children[0].children;
  assert.equal(pixelHeader.children[0].children[1].textContent,'X01');
  assert.equal(pixelHeader.children[0].children[16].textContent,'X16');
  assert.equal(pixelHeader.children[0].children[1].scope,'col');
  assert.equal(pixelBody.children[0].children[0].scope,'row');
  assert.equal(pixelBody.children[0].children[0].textContent,'Y16');
  assert.equal(pixelBody.children[15].children[0].textContent,'Y01');
  const pixelButton=(x,y)=>pixelBody.children[16-y].children[x].children[0];
  assert.equal(pixelButton(1,16).textContent,'3');
  assert.equal(pixelButton(16,1).textContent,'1');
  assert.equal(pixelButton(16,16).textContent,'0');
  assert.ok(pixelFigure.children.some(element=>/X01 to X16 from left to right.*Y16 to Y01 from top to bottom/.test(element.textContent)));
  assert.match(get('gegi-dual-receipt').textContent,/archived_report/);
  assert.ok(!descendants(get('gegi-dual-results')).some(node=>node.textContent.includes('Inspect two-strip trigger pairings')));
  assert.ok(descendants(get('gegi-dual-results')).some(node=>node.textContent.includes('Standard trigger · 5 keV-equivalent per 20 ns ADC sample')));
  assert.ok(descendants(get('gegi-dual-results')).some(node=>node.textContent.includes('predates capture of the fast neighbor readings')));
  const gridText=()=>descendants(pixelFigure).map(element=>element.textContent).join('\n');
  const applyEnergy=descendants(pixelFigure).find(node=>node.textContent==='Apply energy interval');
  const resetEnergy=descendants(pixelFigure).find(node=>node.textContent==='Show all energies');
  const [lowEnergy,highEnergy]=descendants(pixelFigure).filter(node=>node.tagName==='input');
  const combinedPlot=descendants(get('gegi-dual-results')).find(node=>node['aria-label']?.startsWith('Combined slow-energy spectrum'));
  assert.ok(combinedPlot);
  const energyQuery=(params)=>'/api/workflow/gegi-dual/pixel-energy?name=archive&report_sha256='+'8'.repeat(64)+params;
  lowEnergy.value='20';highEnergy.value='40';await applyEnergy.click();
  assert.equal(run('dualFixtureCalls.at(-1)[0]'),energyQuery('&min_kev=20&max_kev=40'));
  assert.match(gridText(),/1 of 4 qualified single-pixel triggers in 20 ≤ E < 40 keV/);
  assert.ok(!descendants(pixelFigure).some(node=>node.tagName==='svg'));
  const beforeReset=run('dualFixtureCalls.length');
  await resetEnergy.click();
  assert.equal(run('dualFixtureCalls.length'),beforeReset);
  assert.match(gridText(),/4 of 7 qualified triggers mapped/);

  const topLeft=pixelButton(1,16),topNeighbor=pixelButton(2,16);
  assert.equal(topLeft.tabIndex,0);
  assert.equal(topNeighbor.tabIndex,-1);
  topLeft.focus();topLeft.onkeydown({key:'ArrowRight',preventDefault(){}});
  assert.equal(fixtureDocument.activeElement,topNeighbor);
  topNeighbor.onkeydown({key:'ArrowLeft',preventDefault(){}});
  assert.equal(fixtureDocument.activeElement,topLeft);
  await topLeft.pressKey('Enter');
  assert.equal(run('dualFixtureCalls.at(-1)[0]'),energyQuery('&x=1&y=16'));
  assert.equal(topLeft['aria-pressed'],'true');
  assert.equal(fixtureDocument.activeElement,topLeft);
  assert.match(gridText(),/3 qualified single-pixel triggers in the full spectrum\. Current map count 3/);
  assert.match(gridText(),/X01 \/ Y16 slow-energy spectrum/);
  lowEnergy.value='20';highEnergy.value='40';
  await highEnergy.onkeydown({key:'Enter',preventDefault(){}});
  assert.equal(run('dualFixtureCalls.at(-1)[0]'),energyQuery('&min_kev=20&max_kev=40&x=1&y=16'));
  assert.match(gridText(),/1 of 4 qualified single-pixel triggers in 20 ≤ E < 40 keV/);
  assert.match(gridText(),/3 qualified single-pixel triggers in the full spectrum\. Current map count 1/);
  assert.equal(topLeft.textContent,'1');
  assert.equal(pixelButton(16,1).textContent,'0');
  assert.ok(combinedPlot.isConnected);
  await pixelButton(16,1).click();
  assert.equal(run('dualFixtureCalls.at(-1)[0]'),energyQuery('&min_kev=20&max_kev=40&x=16&y=1'));
  assert.match(gridText(),/1 qualified single-pixel trigger in the full spectrum\. Current map count 0/);
  assert.match(gridText(),/X16 \/ Y01 slow-energy spectrum/);
  assert.equal(topLeft['aria-pressed'],'false');
  const beforeInvalid=run('dualFixtureCalls.length');lowEnergy.value='40';
  await applyEnergy.click();
  assert.equal(run('dualFixtureCalls.length'),beforeInvalid);
  assert.match(gridText(),/lower bound below the upper bound/);
  lowEnergy.value='500';highEnergy.value='600';await applyEnergy.click();
  assert.match(gridText(),/0 of 4 qualified single-pixel triggers in 500 ≤ E < 600 keV/);
  assert.match(gridText(),/Every cell has zero selected triggers/);
  await resetEnergy.click();
  assert.equal(lowEnergy.value,'');
  assert.equal(highEnergy.value,'');
  assert.equal(run('dualFixtureCalls.at(-1)[0]'),energyQuery('&x=16&y=1'));
  assert.match(gridText(),/4 of 7 qualified triggers mapped/);
  assert.match(gridText(),/1 qualified single-pixel trigger in the full spectrum\. Current map count 1/);
  run('holdPixel=true');
  const oldPixel=topLeft.click();
  get('gegi-dual-job').value='archive';await get('gegi-dual-job').onchange();
  run('releasePixel()');await oldPixel;
  assert.ok(!descendants(get('gegi-dual-results')).some(node=>node.textContent.includes('X01 / Y16 slow-energy spectrum')));
  run(`const emptyMap={...filledMap,status:'empty',counts:blankPixels(),
    totals:{qualified_triggers:2,mapped_single_pixel_triggers:0,multi_strip_energy_triggers:1,triggers_without_energy:1,occupied_pixels:0}};
    showDualJob({...dualFixtureJob,result:{...dualFixtureReport,pixel_map:emptyMap}})`);
  assert.ok(descendants(get('gegi-dual-results')).some(node=>node.textContent.includes('Every cell has zero selected triggers')));
  assert.ok(descendants(get('gegi-dual-results')).some(node=>node.tagName==='table'));
  run(`showDualJob({...dualFixtureJob,result:{...dualFixtureReport,
    pixel_map:{status:'unavailable',reason:'report_changed',counts:null,totals:null}}})`);
  assert.ok(descendants(get('gegi-dual-results')).some(node=>node.textContent.includes('The saved report differs from its completion receipt.')));
  assert.ok(descendants(get('gegi-dual-results')).some(node=>node.tagName==='svg'));
  assert.ok(descendants(get('gegi-dual-results')).every(node=>node.tagName!=='table'));
  const workflowMarkup=fs.readFileSync(__dirname+'/local_workflow.html','utf8').replace(/\s+/g,' ');
  assert.match(workflowMarkup,/place <code>report\.json<\/code> in <code>\.local\/gegi-dual-source\/NAME\//);
  assert.match(workflowMarkup,/<select id="gegi-dual-trigger-profile">\s*<option value="standard">Standard.*<option value="low-energy">Low energy/s);
  run(`const xFirst={contact_id:2,slow_energy_keV:14.9,low:{contact_id:1,fast_keV_equiv:-1.5,flags:[]},
      high:{contact_id:3,fast_keV_equiv:0,flags:[]},fast_ratio:-.1};
    const yFirst={contact_id:33,slow_energy_keV:15.1,low:{contact_id:32,fast_keV_equiv:null,flags:['fast_pileup']},
      high:null,fast_ratio:null};
    const firstFeature={ordinal:1,trigger_time_ns:20,single_pixel_energy_keV:15,x:xFirst,y:yFirst};
    const nextFeature={ordinal:2,trigger_time_ns:80,single_pixel_energy_keV:18,x:{...xFirst,slow_energy_keV:18.2,
      high:{...xFirst.high,fast_keV_equiv:2.1},fast_ratio:-.2},y:{...yFirst,slow_energy_keV:17.8}};
    const dualFeatureJob={...archiveJob,name:'features',report_sha256:'9'.repeat(64),result:{...archiveJob.result,
      single_pixel_features:{status:'available',count:4,fast_area_gate_ns:[0,240],trigger:firstFeature}}};
    let deferFeature=false,finishFeature;
    api=async path=>{dualFixtureCalls.push([path]);if(path.includes('/single-pixel?')){
      const reply={name:dualFeatureJob.name,report_sha256:dualFeatureJob.report_sha256,trigger:nextFeature};
      return deferFeature?new Promise(resolve=>finishFeature=()=>resolve(reply)):reply;
    }return path.endsWith('name=features')?dualFeatureJob:archiveJob;};`);
  get('gegi-dual-job').value='features';await get('gegi-dual-job').onchange();
  const featurePanel=get('gegi-dual-results').children.find(node=>node.tagName==='details');
  assert.match(featurePanel.children[0].textContent,/Inspect single-pixel trigger measurements/);
  featurePanel.open=true;
  const selectedText=()=>descendants(featurePanel).map(element=>element.textContent).join('\n');
  assert.doesNotMatch(selectedText(),/Nominal detector position|constant-fraction time/);
  assert.ok(!descendants(featurePanel).some(element=>element.tagName==='select'));
  assert.match(selectedText(),/0 to 240 ns.*dimensionless/s);
  assert.match(selectedText(),/20 ns after recording start.*Slow energy 15 keV/);
  assert.match(selectedText(),/X02 \(contact 2\).*14\.9 keV.*X01 \(contact 1\) · -1\.5 keV-equivalent.*X03 \(contact 3\) · 0 keV-equivalent/s);
  assert.match(selectedText(),/Y16 \(contact 33\).*15\.1 keV.*Y15 \(contact 32\) · Unavailable · Pileup.*Higher neighbor · Detector edge.*Fast ratio · Unavailable/s);
  const previous=descendants(featurePanel).find(node=>node.textContent==='Previous trigger');
  const next=descendants(featurePanel).find(node=>node.textContent==='Next trigger');
  assert.ok(previous.disabled);
  await next.click();
  assert.equal(run('dualFixtureCalls.at(-1)[0]'),'/api/workflow/gegi-dual/single-pixel?name=features&report_sha256='+'9'.repeat(64)+'&ordinal=2');
  assert.match(selectedText(),/80 ns after recording start.*Slow energy 18 keV.*\+2\.1 keV-equivalent.*Fast ratio · -0\.2/s);
  const input=descendants(featurePanel).find(node=>node.tagName==='input');
  input.value='9';await input.onchange();
  assert.match(selectedText(),/Enter a single-pixel trigger number from 1 through 4/);
  const callCount=run('dualFixtureCalls.length');
  await previous.click();
  assert.equal(run('dualFixtureCalls.length'),callCount);
  assert.match(selectedText(),/20 ns after recording start/);
  run('deferFeature=true');
  const staleRead=next.click();
  get('gegi-dual-job').value='archive';await get('gegi-dual-job').onchange();
  run('finishFeature()');await staleRead;
  assert.ok(descendants(get('gegi-dual-results')).some(node=>node.textContent.includes('predates capture of the fast neighbor readings')));
  assert.ok(!descendants(get('gegi-dual-results')).some(node=>node.textContent.includes('80 ns after recording start')));
  const rejectedPanel=run(`dualAcquisitionTriggerPanel({result:{acquisition_triggers:{status:'available',count:598,
    trigger:{ordinal:598,trigger_time_ns:2000,rise_end_ns:2340,energy_keV:null,x_sum_keV:193.66,y_sum_keV:218.18,
      x_collecting_strips:[3,7],y_collecting_strips:[22,23,30,31],guard_contact_ids:[17,34],
      flags:['guard_collection'],event_energy_flags:['guard_collection','face_energy_mismatch']}}}})`);
  const rejectedText=descendants(rejectedPanel).map(element=>element.textContent).join('\n');
  assert.match(rejectedText,/Slow energy Unavailable/);
  assert.match(rejectedText,/Y05, Y06, Y13, Y14 · Slow strip sum 218.18 keV/);
  assert.match(rejectedText,/X guard, Y guard · Rise ended 340 ns/);
  assert.match(rejectedText,/Event energy flags · guard collection · face energy mismatch/);
  run(`const measuredAxes={x:{status:'estimated',position_mm:4.25,slot:0},
      y:{status:'estimated',position_mm:-9.4,slot:1},z:{status:'estimated',position_mm:-1.3}};
    const positionRows=[{...firstFeature,x:{...xFirst,preamp_cfd50_ns:-1.25},y:{...yFirst,preamp_cfd50_ns:null},
      nominal_position:{status:'uncalibrated_pixel',energy_scope:'outside_tested_range'}},
      {...nextFeature,single_pixel_energy_keV:400,x:{...nextFeature.x,preamp_cfd50_ns:-1.25},
        y:{...nextFeature.y,preamp_cfd50_ns:2.75},nominal_position:{status:'estimated',energy_scope:'within_tested_range',
          method:'direct_strip_calibration',tested_energies_keV:[250,500,662],
          axes:measuredAxes,position_mm:[4.25,-9.4,-1.3]},
        pixel_depth:{status:'estimated',apparent_depth_mm:-1.45,cfd_x_minus_y_ns:-4,evidence_level:'local_independent_off_center_check'}},
      {...nextFeature,ordinal:3,trigger_time_ns:100,single_pixel_energy_keV:680,nominal_position:{status:'partial',
          energy_scope:'outside_tested_range',position_mm:null,method:'family_template_transfer',tested_energies_keV:[500],
          axes:{...measuredAxes,y:{status:'ratio_outside_calibration',position_mm:null,slot:null}}},
        pixel_depth:{status:'outside_calibrated_cfd_range',apparent_depth_mm:null,cfd_x_minus_y_ns:150,evidence_level:'center_calibration_only'}}];
    const positionJob={...dualFeatureJob,name:'position',result:{...dualFeatureJob.result,
      single_pixel_features:{...dualFeatureJob.result.single_pixel_features,trigger:positionRows[0],calibrated_ordinals:[2,3]}}};
    api=async path=>{dualFixtureCalls.push([path]);if(!path.includes('/single-pixel?'))return positionJob;
      const ordinal=Number(new URLSearchParams(path.split('?')[1]).get('ordinal'));
      return {name:positionJob.name,report_sha256:positionJob.report_sha256,trigger:positionRows[ordinal-1]};
    };`);
  get('gegi-dual-job').value='position';await get('gegi-dual-job').onchange();
  const positionPanel=get('gegi-dual-results').children.find(node=>node.tagName==='details');
  const positionText=()=>descendants(positionPanel).map(element=>element.textContent).join('\n');
  const picker=descendants(positionPanel).find(element=>element.tagName==='select');
  assert.deepEqual(picker.children.map(element=>element.value),['','2','3']);
  assert.match(positionText(),/Preamplifier 50% constant-fraction time · -1\.25 ns relative to trigger/);
  assert.match(positionText(),/Preamplifier 50% constant-fraction time · Unavailable/);
  assert.match(positionText(),/This X–Y pixel has no nominal position calibration/);
  assert.match(positionText(),/outside the tested 250–662 keV range/);
  assert.doesNotMatch(positionText(),/Z \(depth\)|displayed coordinates are extrapolations|Apparent CFD depth/);
  picker.value='2';await picker.onchange();
  assert.equal(run('dualFixtureCalls.at(-1)[0]'),'/api/workflow/gegi-dual/single-pixel?name=position&report_sha256='+'9'.repeat(64)+'&ordinal=2');
  assert.match(positionText(),/All three detector coordinates were estimated.*X · 4\.250 mm.*Y · -9\.400 mm.*Z \(depth\) · -1\.300 mm/s);
  assert.match(positionText(),/\+2\.75 ns relative to trigger/);
  assert.match(positionText(),/Direct strip calibration\. Tested range 250–662 keV/);
  assert.match(positionText(),/Apparent CFD depth · -1\.45 mm · CFD X − Y -4 ns · Independent off-center simulation check for this pixel/);
  assert.doesNotMatch(positionText(),/extrapolations/);
  picker.value='3';await picker.onchange();
  assert.match(positionText(),/Only some detector coordinates were estimated.*Y · Unavailable · fast ratio outside calibration/s);
  assert.match(positionText(),/Strip-family template transfer\. Tested at 500 keV/);
  assert.match(positionText(),/differs from the single tested 500 keV scale.*displayed coordinates are extrapolations/);
  assert.doesNotMatch(positionText(),/250–662/);
  assert.doesNotMatch(positionText(),/Y · -9\.400 mm/);
  assert.match(positionText(),/Apparent CFD depth · Unavailable · timing difference outside the calibrated range · CFD X − Y \+150 ns · Pixel-center simulation calibration only/);
  assert.doesNotMatch(positionText(),/-1\.45 mm/);
  run(`function dualPairingCase(ordinal,values){
      const ys=[24,25];
      const pairs=[ys,[...ys].reverse()].map((yOrder,index)=>{
        const sites=yOrder.map((id,i)=>({x_contact_id:11+i,y_contact_id:id,x_energy_keV:values[i],
          y_energy_keV:values[ys.indexOf(id)],energy_keV:(values[i]+values[ys.indexOf(id)])/2}));
        const compatible=sites.every(site=>site.x_energy_keV===site.y_energy_keV);
        const orders=compatible?[[0,1],[1,0]].map(order=>{
          const cosine=1-511*(1/sites[order[1]].energy_keV-1/(values[0]+values[1]));
          const allowed=cosine>=-1&&cosine<=1;
          return {site_index_order:order,kinematically_allowed:allowed,half_angle_deg:allowed?Math.acos(cosine)*180/Math.PI:null};
        }):[];
        const result={energy_compatible:compatible,index,sites,compton_orders:orders};
        if(ordinal===2&&compatible)result.pixel_depths=[
          {status:'estimated',apparent_depth_mm:index+0.25,cfd_x_minus_y_ns:3+index,evidence_level:'local_independent_off_center_check'},
          {status:'collector_cfd_unavailable',apparent_depth_mm:null,cfd_x_minus_y_ns:null,evidence_level:'center_calibration_only'}
        ];
        return result;
      });
      return {ordinal,trigger_time_ns:ordinal*60,energy_keV:values[0]+values[1],
        adc_contacts:[{contact_id:10,collecting:false},{contact_id:11,collecting:true}],two_strip_pairings:{
        compatible_pairing_count:pairs.filter(pair=>pair.energy_compatible).length,pairings:pairs,flags:['overlapping_x_neighborhoods']}};
    }
    const dualPairRows=[dualPairingCase(1,[100,500]),dualPairingCase(2,[300,300])];
    const dualPairJob={...positionJob,name:'pairings',result:{...positionJob.result,
      two_strip_pairings:{status:'available',count:2,trigger:dualPairRows[0]}}};
    api=async path=>{dualFixtureCalls.push([path]);
      if(path.includes('/two-strip-activity?'))return {name:dualPairJob.name,report_sha256:dualPairJob.report_sha256,
        ordinal:1,trigger_time_ns:dualPairRows[0].trigger_time_ns,status:'captured',face_activity:{
          time_ns:Array.from({length:27},(_,i)=>-40+20*i),x_change_keV:Array(27).fill(6),y_change_keV:Array(27).fill(7),
          sample_period_ns:20,quiet_samples:3,coincidence_threshold_keV:5,quiet_threshold_keV:3,saturated_contact_ids:[],
          groups:[{coincident:true,first_active_ns:20,first_coincident_ns:40,last_active_ns:80,right_quiet_visible:true}]}};
      if(path.includes('/two-strip-adc?')){
        const query=new URLSearchParams(path.split('?')[1]),ordinal=Number(query.get('ordinal')),
          contact_id=Number(query.get('contact_id'));
        return {name:dualPairJob.name,report_sha256:dualPairJob.report_sha256,ordinal,contact_id,
          trigger_time_ns:dualPairRows[ordinal-1].trigger_time_ns,status:ordinal===1?'captured':'excluded_history',
          relative_time_ns:ordinal===1?Array.from({length:29},(_,i)=>-80+20*i):null,
          preamp_V:ordinal===1?Array.from({length:29},(_,i)=>(i-10)/1000):null};
      }
      if(!path.includes('/two-strip?'))return dualPairJob;
      const ordinal=Number(new URLSearchParams(path.split('?')[1]).get('ordinal'));
      return {name:dualPairJob.name,report_sha256:dualPairJob.report_sha256,trigger:dualPairRows[ordinal-1]};
    };`);
  get('gegi-dual-job').value='pairings';await get('gegi-dual-job').onchange();
  const pairPanel=get('gegi-dual-results').children.find(node=>node.children[0]?.textContent==='Inspect two-strip trigger pairings (2)');
  const pairText=()=>descendants(pairPanel).map(element=>element.textContent).join('\n');
  assert.match(pairText(),/Slow energy 600 keV/);
  assert.match(pairText(),/Two-strip trigger number \(1–2\)/);
  assert.match(pairText(),/Pileup can produce the same strip pattern.*one fully absorbed photon/s);
  assert.match(pairText(),/One energy-compatible pairing.*Energy-compatible.*X11 100 keV ↔ Y07 100 keV.*Energy-incompatible.*X11 100 keV ↔ Y08 500 keV/s);
  assert.match(pairText(),/1 of 2 interaction orders allowed by energy.*Site 1 → Site 2 · allowed by energy model · scatter angle [\d.]+°.*Site 2 → Site 1 · excluded by energy model/s);
  assert.match(pairText(),/Fast-neighbor geometry · overlapping x neighborhoods/);
  assert.doesNotMatch(pairText(),/Spatial cone|modeled XYZ|Apparent CFD depth|0\.660 mm/);
  assert.ok(!run('dualFixtureCalls').some(([url])=>url.includes('/two-strip-adc?')));
  const findADC=()=>descendants(pairPanel).find(node=>node.children[0]?.textContent==='Inspect simulated ADC samples');
  const firstADC=findADC();firstADC.open=true;await firstADC.ontoggle();
  assert.equal(run('dualFixtureCalls.at(-1)[0]'),'/api/workflow/gegi-dual/two-strip-adc?name=pairings&report_sha256='+'9'.repeat(64)+'&ordinal=1&contact_id=11');
  assert.match(pairText(),/X11 sampled preamplifier · V.*Time relative to trigger.*29 saved ADC samples/s);
  assert.equal(descendants(firstADC).filter(node=>node.tagName==='circle').length,29);
  const stripSelect=descendants(firstADC).find(node=>node.tagName==='select');
  stripSelect.value='10';await stripSelect.onchange();
  assert.match(run('dualFixtureCalls.at(-1)[0]'),/&ordinal=1&contact_id=10$/);
  assert.match(pairText(),/X10 sampled preamplifier · V/);
  stripSelect.value='faces';await stripSelect.onchange();
  assert.match(run('dualFixtureCalls.at(-1)[0]'),/\/two-strip-activity\?name=pairings&report_sha256=9+&ordinal=1$/);
  assert.match(pairText(),/Two-face trigger response.*X face \(solid\) and Y face \(dashed\).*both faces reach threshold at 40 ns/s);
  assert.equal(descendants(firstADC).filter(node=>node.tagName==='polyline').length,2);
  assert.equal(descendants(firstADC).filter(node=>node.tagName==='circle').length,54);
  const pairNext=descendants(pairPanel).find(node=>node.textContent==='Next trigger');
  await pairNext.click();
  assert.equal(run('dualFixtureCalls.at(-1)[0]'),'/api/workflow/gegi-dual/two-strip?name=pairings&report_sha256='+'9'.repeat(64)+'&ordinal=2');
  assert.match(pairText(),/Trigger 2 of 2 · 120 ns/);
  assert.match(pairText(),/Both pairings are energy-compatible/);
  assert.match(pairText(),/X11 300 keV ↔ Y07 300 keV.*Apparent CFD depth · \+0\.25 mm.*X11 300 keV ↔ Y08 300 keV.*Apparent CFD depth · \+1\.25 mm/s);
  assert.match(pairText(),/Apparent CFD depth · Unavailable · collector timing unavailable · Pixel-center simulation calibration only/);
  assert.match(pairText(),/The strip neighborhoods overlap.*0\.660 mm for 32 nearby sites.*0\.074 mm for 36 sites/s);
  assert.doesNotMatch(pairText(),/Spatial cone|modeled XYZ/);
  assert.equal((pairText().match(/2 of 2 interaction orders allowed by energy/g)||[]).length,2);
  assert.ok(pairNext.disabled);
  assert.match(run('dualFixtureCalls.at(-1)[0]'),/\/two-strip\?.*&ordinal=2$/);
  const secondADC=findADC();secondADC.open=true;await secondADC.ontoggle();
  assert.match(pairText(),/overlaps time excluded for uncertain signal history/);
  assert.ok(!descendants(secondADC).some(node=>node.tagName==='svg'));
  // Saved planes are loaded only on opening, and retain physical cell orientation.
  const planeTitle='Measured Compton backprojection on a plane';
  const findPlane=()=>get('gegi-dual-results').children.find(node=>node.children[0]?.textContent===planeTitle);
  assert.equal(findPlane(),undefined);
  assert.match(descendants(get('gegi-dual-results')).find(node=>node.textContent==='Create a measured plane map').href,
    /guide\.html#gegi-plane-reconstruction$/);
  run(`const planeJob={...dualPairJob,name:'plane-fixture',result:{...dualPairJob.result,
      measured_plane:{status:'saved',variants:['saved','uniform-solid-angle']}}};
    const projectedLayer={mass:[[0,0,0,0],[0,.125,0,0],[0,0,.25,0],[0,0,0,.5]],
      triggers:2,triggers_with_geometry:1,allowed_hypotheses:3,hypotheses:1,projected_mass:.875,unresolved_mass:1.125};
    const planeReply={name:planeJob.name,report_sha256:planeJob.report_sha256,
      grid:{x_mm:[-6,-2,2,6],y_mm:[-10,-6,-2,2],assumed_z_mm:40,step_mm:4},
      selection:{two_strip_triggers:2,qualified_energies:3,qualified_triggers:4,energy_windows:'Half-width 2% of the line energy.'},
      model:{plane_prior:'uniform-area',geometry:'Strip-center XY.',ambiguity:'Equal split across allowed orders.',
        limits:'Changing the displayed footprint changes the map.'},
      layers:{all:projectedLayer,'661.657_keV':projectedLayer,other_energy:{mass:Array.from({length:4},()=>[0,0,0,0]),triggers:0,
        triggers_with_geometry:0,allowed_hypotheses:0,hypotheses:0,projected_mass:0,unresolved_mass:0}}};
    const solidLayer={...projectedLayer,mass:[[.125,0,0,0],[0,0,0,0],[0,0,.5,0],[0,0,0,.25]]};
    const solidReply={...planeReply,model:{...planeReply.model,plane_prior:'uniform-solid-angle',
        plane_prior_reference_origin_mm:[0,0,0],plane_prior_coverage_sr:4.123456},
      layers:{...planeReply.layers,all:solidLayer,'661.657_keV':solidLayer}};
    let refusePlane=true;
    api=async path=>{dualFixtureCalls.push([path]);if(!path.includes('/plane?'))return planeJob;
      if(refusePlane)throw Error('The saved finite-plane result belongs to a different acquisition report.');
      return path.includes('prior=uniform-solid-angle')?solidReply:planeReply;};`);
  get('gegi-dual-job').value='plane-fixture';await get('gegi-dual-job').onchange();
  const plane=findPlane();assert.ok(plane);
  assert.ok(!run('dualFixtureCalls').some(([url])=>url.includes('/plane?')));
  plane.open=true;await plane.ontoggle();
  assert.equal(run('dualFixtureCalls.at(-1)[0]'),'/api/workflow/gegi-dual/plane?name=plane-fixture&report_sha256='+'9'.repeat(64));
  const planeText=()=>descendants(plane).map(node=>node.textContent).join(' ');
  assert.match(planeText(),/belongs to a different acquisition report/);
  assert.ok(descendants(get('gegi-dual-results')).some(node=>node.tagName==='table'));
  run('refusePlane=false');plane.open=false;await plane.ontoggle();plane.open=true;await plane.ontoggle();
  assert.match(planeText(),/z = 40 mm.*2 two-strip triggers among 3 measured energies and 4 qualified triggers/);
  assert.match(planeText(),/1 of 3 allowed alternatives projected.*0\.875 projected, 1\.125 unresolved/);
  assert.match(planeText(),/Equal split across allowed orders/);
  assert.match(planeText(),/Saved plane prior · Uniform area \(equal weight per unit area\).*full saved footprint/);
  assert.match(planeText(),/Changing the reconstruction footprint changes the map/);
  const findCanvas=()=>descendants(plane).find(node=>node.tagName==='canvas');
  const fullCanvas=findCanvas(),fullPixels=fullCanvas.pixels;
  assert.match(fullCanvas['aria-label'],/X increases right from -8 to 8 mm.*Y increases up from -12 to 4 mm/);
  assert.deepEqual(fullPixels.slice(12,16),[12,91,120,255]);
  assert.match(planeText(),/Saved footprint X -8 to 8 mm · Y -12 to 4 mm.*Grid spacing 4 × 4 mm/);
  assert.match(planeText(),/0\.875 total · 0\.875 inside view · 0 outside view/);
  const mapControls=()=>descendants(plane).filter(node=>node.tagName==='select');
  const [priorChoice,planeChoice,viewChoice]=mapControls();
  assert.deepEqual(priorChoice.children.map(node=>node.textContent),['Primary saved map · Uniform area','Uniform solid angle']);
  assert.deepEqual(planeChoice.children.map(node=>node.textContent),['All measured energies','Around 661.657 keV','Outside the line windows']);
  assert.deepEqual(viewChoice.children.map(node=>node.textContent),['Full saved footprint','Center half-width crop']);
  const requests=run('dualFixtureCalls.length');
  const savedLayer=run('JSON.stringify(projectedLayer)');
  viewChoice.value='crop';viewChoice.onchange();
  const cropped=findCanvas();
  assert.deepEqual([cropped.width,cropped.height],[2,2]);
  assert.match(cropped['aria-label'],/crop at z = 40 mm.*X increases right from -4 to 4 mm.*Y increases up from -8 to 0 mm/);
  assert.deepEqual(cropped.pixels,[...fullPixels.slice(20,28),...fullPixels.slice(36,44)]);
  assert.match(planeText(),/Showing X -4 to 4 mm · Y -8 to 0 mm \(whole saved cells\)/);
  assert.match(planeText(),/0\.875 total · 0\.375 inside view · 0\.5 outside view/);
  assert.match(planeText(),/The crop keeps the saved cell weights\. Outside-view weight comes from saved cells hidden by the crop/);
  assert.match(planeText(),/Brightest saved cell \(6, 2\) mm · saved image edge · outside crop/);
  assert.match(planeText(),/Shared full-view color scale from 0 to 0\.5 nominal trigger units per cell/);
  planeChoice.value='other_energy';planeChoice.onchange();
  assert.match(planeText(),/This window has no projected trigger mass/);
  assert.match(planeText(),/0 total · 0 inside view · 0 outside view/);
  assert.equal(findCanvas().width,2);
  planeChoice.value='all';planeChoice.onchange();
  viewChoice.value='full';viewChoice.onchange();
  assert.deepEqual(findCanvas().pixels,fullPixels);
  assert.equal(run('JSON.stringify(projectedLayer)'),savedLayer);
  assert.equal(run('dualFixtureCalls.length'),requests);
  planeChoice.value='661.657_keV';planeChoice.onchange();
  viewChoice.value='crop';viewChoice.onchange();
  priorChoice.value='uniform-solid-angle';await priorChoice.onchange();
  assert.match(run('dualFixtureCalls.at(-1)[0]'),/&prior=uniform-solid-angle$/);
  assert.match(planeText(),/Saved plane prior · Uniform solid angle from detector origin \(0, 0, 0\) mm/);
  assert.match(planeText(),/full saved footprint, which subtends 4\.1235 sr at that origin/);
  assert.match(planeText(),/0\.875 total · 0\.5 inside view · 0\.375 outside view/);
  assert.deepEqual(mapControls().map(node=>node.value),['uniform-solid-angle','661.657_keV','crop']);
  assert.equal(findCanvas().width,2);
  priorChoice.value='saved';await priorChoice.onchange();
  assert.match(planeText(),/0\.875 total · 0\.375 inside view · 0\.5 outside view/);
  assert.deepEqual(mapControls().map(node=>node.value),['saved','661.657_keV','crop']);
  console.log('Dual-source Control covers energy intervals, bounded trigger browsing, position calibration transfer, conditional two-strip pairings and saved plane maps.');
  // Fresh mixed-source controls submit both sources together and keep stale
  // selected-electrode replies away from the current candidate's signals.
  assert.match(html,/GeGI two-source acquisition/);
  assert.match(html,/all 34 detector channels/i);
  assert.match(html,/Stop saves the current progress\. Resume continues the same acquisition clock/);
  assert.match(html,/<option value="duration" selected>Steady source · physical duration/);
  assert.match(html,/#gegi-candidate-duration-field\[hidden\]\s*,\s*#gegi-candidate-count-field\[hidden\]\s*\{\s*display\s*:\s*none\s*\}/);
  const candidateDurationInput=html.match(/<input id="gegi-candidate-duration"[^>]*>/)[0];
  const candidateCountInput=html.match(/<input id="gegi-candidate-count"[^>]*>/)[0];
  assert.match(candidateDurationInput,/value="5"/);assert.doesNotMatch(candidateDurationInput,/\bmax=/);
  assert.match(candidateCountInput,/value="100"/);assert.doesNotMatch(candidateCountInput,/\bmax=/);
  assert.match(html,/Duration follows the detector's acquisition clock; the number of new source decays is random/);
  assert.match(html,/Historical readout diagnostic · saved source libraries/);
  for(const [id,value]of Object.entries({'gegi-candidate-mode':'count','gegi-candidate-count':'100','gegi-candidate-seed':'20261120',
    'gegi-candidate-drift-cap':'1000','gegi-candidate-native-method':'legacy',
    'gegi-candidate-name':'fresh-ui-unit','gegi-candidate-activity-a':'185000','gegi-candidate-activity-b':'37000',
    'gegi-candidate-a-x':'-40','gegi-candidate-a-y':'0','gegi-candidate-a-z':'40',
    'gegi-candidate-b-x':'40','gegi-candidate-b-y':'0','gegi-candidate-b-z':'40'}))get(id).value=value;
  run('candidateModeFields()');
  assert.equal(get('gegi-candidate-count-field').hidden,false);
  assert.equal(get('gegi-candidate-duration-field').hidden,true);
  assert.match(get('gegi-candidate-scope').textContent,/positive integer.*default is 100.*no pre-existing/);
  run(`active=false;busy=false;candidateJob=null;candidateBusy=false;let candidateFixtureCalls=[];
    api=async(path,data)=>{candidateFixtureCalls.push([path,data]);return {name:'fresh-ui-unit',status:'running'};};`);
  await run('startCandidateRun()');
  const freshRequest=JSON.parse(run('JSON.stringify(candidateFixtureCalls[0])'));
  assert.equal(freshRequest[0],'/api/workflow/gegi-candidates/start');
  assert.deepEqual(freshRequest[1],{name:'fresh-ui-unit',primary_count:100,seed:20261120,
    activities_bq:[185000,37000],positions_mm:[[-40,0,40],[40,0,40]]});
  get('gegi-candidate-drift-cap').value='250000';get('gegi-candidate-native-method').value='corrected';
  await run('startCandidateRun()');
  assert.equal(run('candidateFixtureCalls.at(-1)[1].drift_cap_ns'),250000);
  assert.equal(run('candidateFixtureCalls.at(-1)[1].corrected_native'),true);
  run('candidateFixtureCalls.pop()');
  get('gegi-candidate-drift-cap').value='1000';get('gegi-candidate-native-method').value='legacy';
  assert.equal(get('gegi-candidate-start').disabled,true);
  assert.equal(get('gegi-candidate-stop').disabled,false);
  assert.equal(get('gegi-candidate-resume').disabled,true);
  run(`api=async(path,data)=>{candidateFixtureCalls.push([path,data]);return {name:'fresh-ui-unit',status:'stop_requested'};};`);
  await get('gegi-candidate-stop').onclick();
  assert.deepEqual(JSON.parse(run('JSON.stringify(candidateFixtureCalls.at(-1))')),
    ['/api/workflow/gegi-candidates/stop',{name:'fresh-ui-unit'}]);
  assert.equal(get('gegi-candidate-stop').disabled,true);
  assert.equal(get('gegi-candidate-resume').disabled,true);
  assert.match(get('gegi-candidate-status').textContent,/Saving progress before stopping/);
  run(`showCandidateJob({name:'fresh-ui-unit',status:'stopped',resumable:true});`);
  assert.equal(get('gegi-candidate-resume').disabled,false);
  assert.match(get('gegi-candidate-status').textContent,/Resume continues with the original sources and acquisition clock/);
  get('gegi-candidate-seed').value='42';get('gegi-candidate-a-x').value='-35';
  run(`api=async(path,data)=>{candidateFixtureCalls.push([path,data]);return {name:'fresh-ui-unit',status:'running',resumable:false};};`);
  await get('gegi-candidate-resume').onclick();
  assert.deepEqual(JSON.parse(run('JSON.stringify(candidateFixtureCalls.at(-1))')),
    ['/api/workflow/gegi-candidates/resume',{name:'fresh-ui-unit'}]);
  assert.equal(get('gegi-candidate-resume').disabled,true);
  assert.equal(get('gegi-candidate-stop').disabled,false);
  get('gegi-candidate-seed').value='20261120';get('gegi-candidate-a-x').value='-40';
  for(const value of ['0','-1','1.5','NaN','Infinity','']){
    get('gegi-candidate-count').value=value;run('candidateJob=null');await run('startCandidateRun()');
    assert.equal(run('candidateFixtureCalls.length'),3);
    assert.match(get('gegi-candidate-status').textContent,/decimal integer|exact safe-integer range/);
  }
  get('gegi-candidate-count').value='20000000';run('candidateJob=null');await run('startCandidateRun()');
  assert.deepEqual(JSON.parse(run('JSON.stringify(candidateFixtureCalls.at(-1))')),
    ['/api/workflow/gegi-candidates/start',{name:'fresh-ui-unit',primary_count:20000000,seed:20261120,
      activities_bq:[185000,37000],positions_mm:[[-40,0,40],[40,0,40]]}]);
  get('gegi-candidate-mode').value='duration';get('gegi-candidate-duration').value='5';
  get('gegi-candidate-mode').onchange();
  assert.equal(get('gegi-candidate-duration-field').hidden,false);
  assert.equal(get('gegi-candidate-count-field').hidden,true);
  assert.match(get('gegi-candidate-scope').textContent,/positive physical duration.*default is 5 seconds.*source equilibrium model; electronics start quiet/);
  run(`api=async(path,data)=>{candidateFixtureCalls.push([path,data]);return {name:'fresh-ui-unit',status:'running',duration_s:5};};`);
  await run('startCandidateRun()');
  assert.deepEqual(JSON.parse(run('JSON.stringify(candidateFixtureCalls.at(-1))')),
    ['/api/workflow/gegi-candidates/start',{name:'fresh-ui-unit',duration_s:5,seed:20261120,
      activities_bq:[185000,37000],positions_mm:[[-40,0,40],[40,0,40]]}]);
  for(const value of ['0','-1','NaN','Infinity','']){
    get('gegi-candidate-duration').value=value;run('candidateJob=null');await run('startCandidateRun()');
    assert.equal(run('candidateFixtureCalls.length'),5);
    assert.match(get('gegi-candidate-status').textContent,/finite|positive/);
  }
  get('gegi-candidate-duration').value='90.09';run('candidateJob=null');await run('startCandidateRun()');
  assert.deepEqual(JSON.parse(run('JSON.stringify(candidateFixtureCalls.at(-1))')),
    ['/api/workflow/gegi-candidates/start',{name:'fresh-ui-unit',duration_s:90.09,seed:20261120,
      activities_bq:[185000,37000],positions_mm:[[-40,0,40],[40,0,40]]}]);
  get('gegi-candidate-duration').value='5';
  run(`showCandidateJob({name:'duration-progress',status:'running',duration_s:90.09,
    progress:{acquisition_time_ns:2e9,new_parent_decays:1001,initial_daughter_decays:73}});`);
  const durationProgressText=descendants(get('gegi-candidate-summary')).map(item=>item.textContent).join(' ');
  assert.match(durationProgressText,/Physical acquisition time: 2 \/ 90\.09 s/);
  assert.match(durationProgressText,/New parent decays: 1001 · Initial-daughter decays: 73/);
  const physicalProgress=descendants(get('gegi-candidate-summary')).find(item=>item.tagName==='progress');
  assert.equal(physicalProgress.max,90.09);assert.equal(physicalProgress.value,2);
  run(`candidateJob={name:'saved-candidate',report_sha256:'a'.repeat(64)};
    let candidateResolvers=[];api=(path)=>{candidateFixtureCalls.push([path]);return new Promise(resolve=>candidateResolvers.push(resolve));};`);
  get('gegi-candidate-trigger').value='683';get('gegi-candidate-contact').value='4';
  get('gegi-candidate-record').textContent='old trigger';
  const firstCandidate=run('loadCandidateEvent()');
  assert.equal(get('gegi-candidate-record').textContent,'');
  get('gegi-candidate-contact').value='5';const secondCandidate=run('loadCandidateEvent()');
  run(`const candidateReply=cid=>({trigger_id:683,contact_id:cid,channel:{fast_signal_keV_equiv:-17,
    slow_energy_keV:null,preamp_cfd50_ns:null,flags:['slow_below_threshold']},sample_period_ns:20,
    trace:{time_ns:[-20,0,20],adc_codes:[0,-1,0],preamp_V:[0,-0.01,0],fast_V:[0,-0.02,0],slow_keV:[0,-1,0]},
    card:{energy_keV:662},identities:[],event_flags:[],filter_scope:'Exact saved context.'});
    candidateResolvers[0](candidateReply(4));`);
  await firstCandidate;
  assert.equal(get('gegi-candidate-plots').children.length,0);
  run('candidateResolvers[1](candidateReply(5))');await secondCandidate;
  assert.equal(get('gegi-candidate-plots').children.length,3);
  assert.match(get('gegi-candidate-event-status').textContent,/Original trigger 683 · electrode 5/);
  assert.equal(get('gegi-candidate-features').children[0].children[0].children[0].textContent,'-17');
  assert.equal(get('gegi-candidate-features').children[0].children[1].children[0].textContent,'Unavailable');
  assert.match(run('candidateFixtureCalls.at(-1)[0]'),/trigger_id=683&contact_id=5$/);
  assert.match(get('gegi-candidate-record').textContent,/"trigger_id": 683/);
  console.log('Fresh mixed-source Control preserves both source settings, configurable counts/durations, original trigger/electrode selection, signed/null fast/slow values and stale-response guards.');
  // Interaction results reopen by original trigger and the paired calibration.
  run(`candidateJob={name:'student-candidate',status:'completed',report_sha256:'a'.repeat(64)};
    showCandidateOptions({jobs:[candidateJob],reconstruction_calibrations:[{id:'paired-native-bank',label:'Matching center and direct bank'}]});
    const interactionJob=candidateJob;
    const interactionFit={status:'fitted',current_response_status:'nominal_noise_consistent',point_estimate_status:'available_local_estimate',
      optimization_status:'stopped_no_decrease',stop_reason:'backtracking_did_not_reduce_native_chi2',
      alternatives:[{positions_mm:[[1.25,-2.5,3.75],[-4,5,6]],energies_keV:[201.25,460.407],onset_relative_to_trigger_ns:-7.5,
        optimization_status:'stopped_no_decrease',weight:1}]};
    const interactionReply={name:interactionJob.name,report_sha256:interactionJob.report_sha256,original_trigger_id:683,
      calibration_id:'paired-native-bank',status:'completed',reused:true,result:{kind:'candidate_interaction_result',status:'fitted',method:'native_refined',
        observation:{original_trigger_id:683,measured_energy_keV:661.657,all_contact_ids:Array.from({length:34},(_,i)=>i+1)},fit:interactionFit,
        position_interface:{kind:'gegi_native_local_position_interface_v1',cases:[{original_trigger_id:683,status:'fitted',position_fit_state:interactionFit,
          orders:[{site_index_order:[0,1]},{site_index_order:[1,0]}],conditional_represented_mass:0.9,conditional_unknown_mass:0.1}]}}};
    let interactionCalls=[];
    api=async(path,data)=>{interactionCalls.push([path,data]);return interactionReply;};`);
  get('gegi-candidate-reconstruction-trigger').value='683';
  await run('loadCandidateReconstruction(true)');
  assert.equal(get('gegi-candidate-reconstruction-calibration').value,'paired-native-bank');
  assert.match(run('interactionCalls.at(-1)[0]'),/reconstruction\?name=student-candidate&report_sha256=a{64}&trigger_id=683&calibration_id=paired-native-bank$/);
  const interactionText=()=>descendants(get('gegi-candidate-reconstruction-result')).map(item=>item.textContent).join(' ');
  assert.match(get('gegi-candidate-reconstruction-status').textContent,/Original trigger 683 · Available local fit · opened saved result/);
  assert.match(interactionText(),/Measured energy · keV 661\.657.*Retained fit alternatives 1.*Electrode identities 34/);
  assert.match(interactionText(),/Optimizer: stopped no decrease · backtracking did not reduce native chi2/);
  assert.match(interactionText(),/Site X · mm Y · mm Z · mm Energy · keV.*1 1\.25 -2\.5 3\.75 201\.25.*2 -4 5 6 460\.407/);
  assert.match(interactionText(),/Common onset relative to trigger: -7\.5 ns/);
  assert.match(interactionText(),/Retained photon orders: 1 → 2 and 2 → 1/);
  assert.match(interactionText(),/represented mass 0\.9 · unresolved mass 0\.1/);
  assert.equal(JSON.parse(get('gegi-candidate-reconstruction-record').textContent).result.observation.original_trigger_id,683);
  run(`showCandidateReconstruction({...interactionReply,result:{...interactionReply.result,status:'ambiguous',
      fit:{...interactionFit,status:'ambiguous',alternatives:[interactionFit.alternatives[0],{...interactionFit.alternatives[0],
        positions_mm:[[3,2,1],[6,5,4]],energies_keV:[300,361.657],weight:0.4}]}}},candidateReconstructionRequest());`);
  assert.match(get('gegi-candidate-reconstruction-status').textContent,/Ambiguous interaction fit/);
  assert.match(interactionText(),/Retained fit alternatives 2/);
  assert.match(interactionText(),/Alternative 2 · relative fit weight 0\.4/);
  assert.match(interactionText(),/300/);
  run('resetCandidateReconstruction()');await run('loadCandidateReconstruction()');
  assert.equal(run('interactionCalls.filter(([,data])=>data).length'),0);
  assert.match(interactionText(),/661\.657/);
  run(`let interactionResolve;api=(path,data)=>{interactionCalls.push([path,data]);return new Promise(resolve=>interactionResolve=resolve);};`);
  const staleInteraction=run('loadCandidateReconstruction(true)');
  get('gegi-candidate-reconstruction-trigger').value='684';get('gegi-candidate-reconstruction-trigger').oninput();
  run('interactionResolve(interactionReply)');await staleInteraction;
  assert.equal(get('gegi-candidate-reconstruction-result').children.length,0);
  assert.equal(get('gegi-candidate-reconstruction-record').textContent,'');
  run(`const rejectedInteraction={...interactionReply,original_trigger_id:684,reused:false,result:{status:'not_retained_rejected_rise',method:'unavailable',
      observation:{original_trigger_id:684,measured_energy_keV:null,all_contact_ids:[]},fit:{status:'not_retained_rejected_rise',alternatives:[]},
      reason:'Original rise was rejected; no candidate ADC was retained.'}};
    api=async(path,data)=>{interactionCalls.push([path,data]);
      if(path.includes('/event?'))throw Error('Original trigger has no retained candidate waveform.');
      if(path.includes('/state?'))return interactionJob;
      if(path.endsWith('/reconstruct'))return {...rejectedInteraction,result:undefined};
      if(path.includes('/reconstruction?'))return rejectedInteraction;
      return {...rejectedInteraction,status:'not_started',result:undefined};};`);
  get('gegi-candidate-job').value='student-candidate';
  await get('gegi-candidate-reconstruct').onclick();await run('Promise.resolve()');
  assert.deepEqual(JSON.parse(run("JSON.stringify(interactionCalls.find(([path])=>path.endsWith('/reconstruct')))")),
    ['/api/workflow/gegi-candidates/reconstruct',{name:'student-candidate',report_sha256:'a'.repeat(64),trigger_id:684,calibration_id:'paired-native-bank'}]);
  assert.equal(get('gegi-candidate-trigger').value,'684');
  assert.equal(get('gegi-candidate-plots').children.length,0);
  assert.match(get('gegi-candidate-event-status').textContent,/no retained candidate waveform/);
  assert.match(get('gegi-candidate-reconstruction-status').textContent,/Original trigger 684 · Rejected rise · no retained candidate ADC/);
  assert.match(interactionText(),/Measured energy · keV Unavailable.*Retained fit alternatives 0/);
  assert.doesNotMatch(interactionText(),/1\.25|Common onset/);
  const beforeInvalidTrigger=run('interactionCalls.length');
  get('gegi-candidate-reconstruction-trigger').value='1.5';await get('gegi-candidate-reconstruct').onclick();
  assert.equal(run('interactionCalls.length'),beforeInvalidTrigger);
  assert.match(get('gegi-candidate-reconstruction-status').textContent,/decimal integer/);
  get('gegi-candidate-reconstruction-trigger').value='683';get('gegi-candidate-reconstruction-trigger').oninput();
  run(`api=async()=>({...interactionReply,calibration_id:'wrong-bank'});`);
  await run('loadCandidateReconstruction()');
  assert.match(get('gegi-candidate-reconstruction-status').textContent,/identities differ/);
  assert.equal(get('gegi-candidate-reconstruction-result').children.length,0);
  run(`const runningInteraction={...interactionReply,status:'running',result:undefined};
    api=async(path,data)=>{interactionCalls.push([path,data]);
      if(path.endsWith('/reconstruction-stop'))return {status:'stop_requested'};
      if(path.includes('/state?'))return interactionJob;
      return {...runningInteraction,status:'stopped'};};
    showCandidateReconstruction(runningInteraction,candidateReconstructionRequest());`);
  assert.equal(get('gegi-candidate-reconstruct').disabled,true);
  assert.equal(get('gegi-candidate-reconstruction-stop').hidden,false);
  await get('gegi-candidate-reconstruction-stop').onclick();
  assert.deepEqual(JSON.parse(run("JSON.stringify(interactionCalls.find(([path])=>path.endsWith('/reconstruction-stop')))")),
    ['/api/workflow/gegi-candidates/reconstruction-stop',{name:'student-candidate'}]);
  assert.equal(get('gegi-candidate-reconstruct').textContent,'Resume reconstruction');
  assert.equal(get('gegi-candidate-reconstruction-stop').hidden,true);
  run(`const importedCandidate={name:'student-import',status:'completed',report_sha256:'b'.repeat(64),
      result:{counts:{qualified_triggers:2},storage_counts:{saved_candidates:0,rejected_rises:2},
        artifacts:{'compton-candidates.sqlite':{bytes:16384}},live_time_ns:1e6}};
    api=async(path,data)=>{interactionCalls.push([path,data]);
      if(path.endsWith('/register'))return importedCandidate;
      if(path.endsWith('/options'))return {jobs:[importedCandidate],reconstruction_calibrations:[{id:'paired-native-bank',label:'Matching calibration'}]};
      if(path.includes('/list?'))return {total:0,items:[]};throw Error('Unexpected import call: '+path);};`);
  get('gegi-candidate-import-name').value='student-import';get('gegi-candidate-import-ref').value='.local/my-own-acquisition';
  await get('gegi-candidate-register').onclick();await run('Promise.resolve()');
  assert.deepEqual(JSON.parse(run("JSON.stringify(interactionCalls.find(([path])=>path.endsWith('/register')))")),
    ['/api/workflow/gegi-candidates/register',{name:'student-import',run_ref:'.local/my-own-acquisition'}]);
  assert.equal(get('gegi-candidate-job').value,'student-import');
  assert.equal(run('candidateJob.name'),'student-import');
  assert.equal(run('runDetailKind'),'gegi');
  assert.equal(get('gegi-candidate-view').hidden,false);
  run(`resetCandidateReconstruction();candidateJob=null;`);
  get('gegi-candidate-reconstruction-calibration').value='';get('gegi-candidate-reconstruction-trigger').value='';
  console.log('Student interaction Control: existing-run registration, paired calibration, exact original-ID request, saved reopen, all34 count, measured/fitted units, multiple alternatives/orders/unknown, separate optimizer status, rejected-rise nulls, stale identity clearing and stage Stop/Resume passed; mocked API only.');
  get('gegi-candidate-estimate-count').value='20000000';
  run(`let storageEstimateCalls=[],resolveStorageEstimate;api=path=>{storageEstimateCalls.push(path);return new Promise(resolve=>resolveStorageEstimate=resolve);};`);
  const pendingEstimate=run('estimateCandidateStorage()');
  assert.match(run('storageEstimateCalls[0]'),/estimate\?total_parents=20000000&activity_a_bq=185000&a_x=-40&a_y=0&a_z=40&activity_b_bq=37000&b_x=40&b_y=0&b_z=40$/);
  run(`const storageEstimateReply={total_parents:20000000,planning_range_bytes:[2*1024**3,3*1024**3],
    shared_field_cache_bytes:857068900,execution_primary_limit:null,execution_duration_limit_s:null};resolveStorageEstimate(storageEstimateReply);`);
  await pendingEstimate;
  assert.match(get('gegi-candidate-storage').textContent,/20,000,000 total source decays: saved candidate core 2\.00–3\.00 GiB/);
  assert.match(get('gegi-candidate-storage').textContent,/cache 0\.80 GiB, counted once/);
  assert.match(get('gegi-candidate-storage').textContent,/Additional fresh-run records have not been measured.*Future peak temporary storage has not been forecast/);
  assert.match(get('gegi-candidate-storage').textContent,/Defaults are 100 new parent decays or 5 physical seconds.*requested acquisition/);
  const staleEstimate=run('estimateCandidateStorage()');
  get('gegi-candidate-a-x').value='-39';get('gegi-candidate-a-x').oninput();
  run('resolveStorageEstimate(storageEstimateReply)');await staleEstimate;
  assert.match(get('gegi-candidate-storage').textContent,/Source or planning count changed/);
  assert.doesNotMatch(get('gegi-candidate-storage').textContent,/2\.00–3\.00/);
  assert.equal(get('gegi-candidate-estimate').disabled,false);
  run(`api=async()=>{throw Error('A changed source position needs a matching measured reference.');};`);
  await run('estimateCandidateStorage()');
  assert.match(get('gegi-candidate-storage').textContent,/Storage estimate unavailable:.*matching measured reference/);
  run(`api=async()=>({...storageEstimateReply,whole_retained_planning_range_bytes:[12*1024**3,15*1024**3],
    whole_retained_with_shared_planning_range_bytes:[14*1024**3,17*1024**3],
    complete_pipeline_with_shared_planning_range_bytes:[15*1024**3,18*1024**3],analysis_extension:{shared_calibration_once_bytes:303891603},
    complete_pipeline_runtime_prediction:{planning_range_seconds:[124*3600,125*3600]},
    runtime_prediction:{planning_range_seconds:[122*3600,123*3600]}});`);
  await run('estimateCandidateStorage()');
  assert.match(get('gegi-candidate-storage').textContent,/whole retained run 12\.00–15\.00 GiB.*cache and existing external evidence once: 14\.00–17\.00 GiB/);
  assert.match(get('gegi-candidate-storage').textContent,/active processing 122\.0–123\.0 hours at the measured reference rates.*Future peak temporary storage has not been forecast/);
  assert.match(get('gegi-candidate-storage').textContent,/optional source-plane imaging: 15\.00–18\.00 GiB.*shared waveform calibration once \(0\.28 GiB\)/);
  assert.match(get('gegi-candidate-storage').textContent,/Including optional imaging: 124\.0–125\.0 active hours under the same conditional scaling/);
  run(`candidateJob={name:'startup-fixture',report_sha256:'c'.repeat(64)};
    showCandidateJob({...candidateJob,status:'completed',result:{counts:{qualified_triggers:0},
      storage_counts:{saved_candidates:0,rejected_rises:0},artifacts:{'compton-candidates.sqlite':{bytes:16384}},
      live_time_ns:400000,source:{initial_parents:100,zero_deposit_parents:93,nonzero_parents:7,delayed_groups_after_acquisition:7},
      identity:{source_config:{initial_state:{policy:'new_parent_decays_empty_daughters_at_start'}}}}});`);
  const startupText=descendants(get('gegi-candidate-summary')).map(item=>item.textContent).join(' ');
  assert.match(startupText,/no pre-existing daughters at t = 0/);
  assert.match(startupText,/Delayed deposit groups beyond this acquisition: 7/);
  run(`candidateJob={name:'steady-fixture',report_sha256:'d'.repeat(64)};
    showCandidateJob({...candidateJob,status:'completed',result:{counts:{qualified_triggers:0},
      storage_counts:{saved_candidates:0,rejected_rises:0},artifacts:{'compton-candidates.sqlite':{bytes:16384}},
      live_time_ns:5e9,source:{initial_parents:1001,initial_daughter_decays:73,transport_primaries:1074,
        zero_deposit_parents:1000,nonzero_parents:1,zero_deposit_initial_daughters:70,nonzero_initial_daughters:3},
      identity:{source_config:{initial_state:{policy:'secular_equilibrium_poisson_daughters_v1',
        initial_daughter_mean_population:44120000.5}}}}});`);
  const steadyText=descendants(get('gegi-candidate-summary')).map(item=>item.textContent).join(' ');
  assert.match(steadyText,/New parent decays: 1001 · Initial-daughter decays: 73 · Transported roots: 1074/);
  assert.match(steadyText,/New parents without Ge deposits: 1000 · New parents with Ge deposits: 1/);
  assert.match(steadyText,/Initial daughters without Ge deposits: 70 · Initial daughters with Ge deposits: 3/);
  assert.match(steadyText,/source equilibrium model\. Electronics start quiet with zero signal history/);
  assert.match(steadyText,/Mean initial daughter population:.*a statistical mean, separate from executed decay counts/);
  assert.doesNotMatch(steadyText,/no pre-existing daughters/);
  // Candidate imaging uses completed fresh records directly, without legacy libraries.
  assert.match(html,/Analyze all two-strip candidates/);
  assert.match(html,/\.local\/gegi-center-calibration\.npz/);
  run(`busy=false;active=false;candidateBusy=false;
    const candidateMapRow={analysis_id:'candidate-imaging.json.gz',analysis_sha256:'1'.repeat(64),
      scope:'all_two_strip_candidates',z_mm:40,plane_prior:'uniform-area'};
    const candidatePartialRow={...candidateMapRow,analysis_id:'candidate-imaging-prefix.json.gz',
      analysis_sha256:'2'.repeat(64),scope:'explicit_analysis_subset'};
    const candidateMapJob={name:'candidate-map',status:'completed',report_sha256:'e'.repeat(64),
      analysis_maps:[candidateMapRow,candidatePartialRow],result:{counts:{qualified_triggers:4},
        storage_counts:{saved_candidates:2,rejected_rises:2},artifacts:{'compton-candidates.sqlite':{bytes:16384}},
        live_time_ns:5e9,source:{initial_parents:1000,initial_daughter_decays:70}}};
    const candidateMapReply={...planeReply,name:candidateMapJob.name,report_sha256:candidateMapJob.report_sha256,
      kind:'gegi_continuous_measured_plane_backprojection_v1',analysis_id:candidateMapRow.analysis_id,
      analysis_sha256:candidateMapRow.analysis_sha256,input_sha256:{acquisition:candidateMapJob.report_sha256},
      selection:{...planeReply.selection,clock_live_time_ns:5e9,qualified_adc_live_time_ns:4e9},
      model:{...planeReply.model,normalization:'Uniform area, normalized on the saved grid.'},
      candidate_analysis:{scope:'all_two_strip_candidates',selected_original_trigger_ids:[61,683],two_strip_candidates:2,
        source_census:{initial_parents:1000,initial_daughter_decays:70,unavailable_native_groups:3},
        excluded_intervals_ns:[[0,1e9]]}};
    const candidatePartialReply={...candidateMapReply,analysis_id:candidatePartialRow.analysis_id,
      analysis_sha256:candidatePartialRow.analysis_sha256,candidate_analysis:{...candidateMapReply.candidate_analysis,
        scope:'explicit_analysis_subset',selected_original_trigger_ids:[61]}};
    const savedRange={range_id:'r'.repeat(64),range_sha256:'b'.repeat(64),file:'candidate-range-profiled.json',
      radial_search_mm:[20,10000],radial_points:49,profile_background:true,current_solver:false};
    candidateMapReply.range_options=[savedRange];
    const profileFit={position_mm:[-39.49,-0.21,38.55],center_distance_mm:55.19,score_gain_over_far_field:6.5,
      profile_diagnostic:{score_drop:2,upper_open:false,lower_open:false,far_field_supported:false},
      radial_profile:[{center_distance_mm:20,loss_from_best_score:4},{center_distance_mm:55.19,loss_from_best_score:0},
        {center_distance_mm:10000,loss_from_best_score:6.5}]};
    const scoredRange={status:'conditional_scores_computed',accounting:{selected_triggers:2,triggers_with_geometry:1,
      allowed_saved_geometry_orders:2,projected_trigger_mass:0.875,unresolved_trigger_mass:1.125},
      split_trigger_counts:[1,1],selected_original_trigger_ids:[61,683],split_position_difference_mm:1.64,
      background_position_difference_mm:5.98,fits:{primary:profileFit,no_extra_background:profileFit,
        first_clock_half:profileFit,second_clock_half:profileFit,profiled_background:{...profileFit,
          profile_diagnostic:{...profileFit.profile_diagnostic,far_field_supported:true}}}};
    const rangeReply={name:candidateMapJob.name,report_sha256:candidateMapJob.report_sha256,
      analysis_id:candidateMapRow.analysis_id,analysis_sha256:candidateMapRow.analysis_sha256,range_result:savedRange,
      result:{input_sha256:candidateMapRow.analysis_sha256,input_bindings:candidateMapReply.input_sha256,
        model:{radial_search_mm:[20,10000]},source_sha256:{solver:'d'.repeat(64)},
        fits:{'661.657_keV':scoredRange,'1173.23_keV':scoredRange,'1332.49_keV':scoredRange,cobalt_both_lines:scoredRange}}};
    const contributionReply={name:candidateMapJob.name,report_sha256:candidateMapJob.report_sha256,
      analysis_id:candidateMapRow.analysis_id,analysis_sha256:candidateMapRow.analysis_sha256,
      offset:0,total:1,page_size:10,layer:'all',peak:{position_mm:[6,2,40],on_image_edge:true,mass:0.5},
      items:[{original_trigger_id:683,energy_keV:1173.25,peak_cell_share:0.25,pairings:[{index:0,
        cells:[[5,24],[8,27]],center_fit_diagnostics:{waveform:{weighted_residual_rms:32.5,
          parameter_boundaries:{z1_mm:'upper'},compatibility:{contact_ids:[5,34],fitted_contact_ids:[5],
            adc_rms_codes:[3,10],adc_peak_codes:[6,-24],adc_peak_time_ns:[4,20]}}},
        waveform_position_model:'center',lateral_calibration_support:[false,true],
        lateral_fallback_reason:'lateral_optimizer_did_not_converge',
        orders:[{order:[1,0],peak_cell_mass:0.125}]}]}]};
    let candidateAnalysisCalls=[];
    api=async(path,data)=>{candidateAnalysisCalls.push([path,data]);
      if(path.endsWith('/options'))return {jobs:[{name:candidateMapJob.name,status:'completed'}],calibrations:[{id:'external-calibration',label:'Imported separate calibration'}],
        lateral_calibrations:[{id:'external-lateral',label:'Imported lateral corrections'}]};
      if(path.endsWith('/analyze'))return {status:'completed',reused:true,...candidateMapRow};
      if(path.includes('/state?'))return candidateMapJob;
      if(path.includes('/list?'))return {items:[],total:0,offset:0};
      if(path.endsWith('/range'))return {status:'completed',reused:true,...savedRange};
      if(path.includes('/range?'))return rangeReply;
      if(path.includes('/contributors?'))return contributionReply;
      if(path.includes('/event?'))return candidateReply(5);
      return path.includes('candidate-imaging-prefix')?candidatePartialReply:candidateMapReply;};`);
  await run('refreshCandidateRuns()');
  assert.equal(get('gegi-candidate-calibration').value,'external-calibration');
  assert.equal(get('gegi-candidate-lateral-calibration').value,'');
  assert.match(get('gegi-candidate-lateral-calibration').children.at(-1).textContent,/Lateral where calibrated/);
  get('gegi-candidate-job').value='candidate-map';
  run('showCandidateJob(candidateMapJob)');await run('Promise.resolve()');
  assert.equal(get('gegi-candidate-imaging').hidden,false);
  assert.equal(get('gegi-candidate-map').value,'candidate-imaging.json.gz');
  assert.match(get('gegi-candidate-map').children.at(-1).textContent,/Selected 2×2 candidates/);
  for(const [id,value]of Object.entries({z:'40',extent:'120',step:'4',sigma:'5'}))get('gegi-candidate-plane-'+id).value=value;
  get('gegi-candidate-plane-prior').value='uniform-area';
  await get('gegi-candidate-analyze').onclick();
  const analyzeCall=JSON.parse(run("JSON.stringify(candidateAnalysisCalls.find(([path])=>path.endsWith('/analyze')))"));
  assert.deepEqual(analyzeCall,['/api/workflow/gegi-candidates/analyze',{name:'candidate-map',report_sha256:'e'.repeat(64),
    calibration_id:'external-calibration',z_mm:40,extent_mm:120,step_mm:4,sigma_deg:5,plane_prior:'uniform-area'}]);
  const candidateMapText=()=>descendants(get('gegi-candidate-map-view')).map(node=>node.textContent).join(' ');
  assert.match(get('gegi-candidate-analysis-status').textContent,/Full analysis · 2 of 2 two-strip candidates/);
  assert.match(candidateMapText(),/4 qualified triggers · 3 measured energies · 2 two-strip candidates.*4 of 5 s qualified/);
  assert.match(candidateMapText(),/1000 new parents · 70 initial-daughter decays.*unavailable: 3/);
  assert.match(candidateMapText(),/Assumed plane z = 40 mm; saved prior uniform-area/);
  assert.match(candidateMapText(),/0\.875 projected and 1\.125 unresolved/);
  assert.match(candidateMapText(),/selected_original_trigger_ids[\s\S]*61[\s\S]*683/);
  const candidateCanvas=descendants(get('gegi-candidate-map-view')).find(node=>node.tagName==='canvas');
  assert.match(candidateCanvas['aria-label'],/X increases right from -8 to 8 mm.*Y increases up from -12 to 4 mm/);
  const candidateButton=label=>descendants(get('gegi-candidate-map-view')).find(node=>node.tagName==='button'&&node.textContent===label);
  assert.equal(run("candidateAnalysisCalls.filter(([path])=>path.includes('/range')).length"),0);
  await candidateButton('Open saved range analysis').onclick();
  assert.match(candidateMapText(),/Archived range analysis opened with its recorded solver version/);
  assert.match(candidateMapText(),/55.19 Closed on sampled range 6.50/);
  assert.match(candidateMapText(),/Infinite distance within score drop.*Clock halves 1.64 mm/s);
  assert.match(candidateMapText(),/Original selected trigger IDs and solver provenance[\s\S]*61[\s\S]*683/);
  assert.ok(descendants(get('gegi-candidate-map-view')).some(node=>node.tagName==='canvas'&&
    node['aria-label']?.includes('Radial profile score loss')));
  await candidateButton('Run 3D range analysis').onclick();
  const rangeRequest=JSON.parse(run("JSON.stringify(candidateAnalysisCalls.find(([path])=>path.endsWith('/range'))[1])"));
  assert.deepEqual(rangeRequest,{name:'candidate-map',report_sha256:'e'.repeat(64),analysis_id:'candidate-imaging.json.gz',
    analysis_sha256:'1'.repeat(64),radius_min_mm:20,radius_max_mm:10000,profile_background:false});
  await candidateButton('Inspect peak contributors').onclick();
  assert.match(candidateMapText(),/Brightest cell \(6, 2, 40\) mm · image edge.*Trigger 683 · 1173.25 keV · 25% of peak cell/);
  assert.match(candidateMapText(),/waveform residual RMS 32.5 in noise-scale units · order 2 → 1 · 25% of peak cell/);
  assert.match(candidateMapText(),/Center fit · site 1 has no lateral grid · site 2 has a lateral grid · with a failed lateral optimizer/);
  assert.match(candidateMapText(),/Residuals across all 34 electrodes.*z1_mm upper.*5 Fit electrode 3 6 4\s+34 Other electrode 10 -24 20/);
  await candidateButton('Open trigger 683 waveforms').onclick();
  assert.equal(get('gegi-candidate-contact').children.length,34);
  assert.equal(get('gegi-candidate-trigger').value,'683');
  assert.match(get('gegi-candidate-event-status').textContent,/Original trigger 683 · electrode 5/);
  const observeCandidateApi=run('api');
  run(`let resolveContributors;api=()=>new Promise(resolve=>resolveContributors=resolve);`);
  const staleContributors=candidateButton('Inspect peak contributors').onclick();
  const candidateLayer=descendants(get('gegi-candidate-map-view')).find(node=>node.tagName==='select');
  candidateLayer.value=candidateLayer.children.find(option=>option.value!=='all').value;candidateLayer.onchange();
  run('resolveContributors(contributionReply)');await staleContributors;
  assert.equal(candidateButton('Open trigger 683 waveforms'),undefined);
  context.restoreCandidateApi=observeCandidateApi;run('api=restoreCandidateApi');
  await get('gegi-candidate-open-map').onclick();
  assert.equal(run("candidateAnalysisCalls.filter(([path])=>path.endsWith('/analyze')).length"),1);
  get('gegi-candidate-compatibility').checked=true;
  get('gegi-candidate-lateral-calibration').value='external-lateral';
  await get('gegi-candidate-analyze').onclick();
  assert.equal(run("candidateAnalysisCalls.filter(([path])=>path.endsWith('/analyze')).at(-1)[1].compatibility"),true);
  assert.equal(run("candidateAnalysisCalls.filter(([path])=>path.endsWith('/analyze')).at(-1)[1].lateral_calibration_id"),'external-lateral');
  get('gegi-candidate-shared-strip').checked=true;
  run(`candidateMapRow.include_shared_strip=true;
    candidateMapReply.shared_strip_plane={scope:'all_shared_strip_candidates',original_trigger_ids:[780],
      population:{shared_strip_candidates:1},fit_status_counts:{scored:1},omitted_original_trigger_count:0,
      model:{...candidateMapReply.model,geometry:'Shared-strip fitted depths'},
      layers:{...candidateMapReply.layers,all:{...candidateMapReply.layers.all,triggers:1,triggers_with_geometry:1,
        projected_mass:1,unresolved_mass:0}}};`);
  await get('gegi-candidate-analyze').onclick();
  assert.equal(run("candidateAnalysisCalls.filter(([path])=>path.endsWith('/analyze')).at(-1)[1].include_shared_strip"),true);
  const topologyChoice=descendants(get('gegi-candidate-map-view')).find(node=>node.tagName==='select'&&
    node.children.some(option=>option.value==='shared'));
  topologyChoice.value='shared';topologyChoice.onchange();
  assert.match(candidateMapText(),/1 triggers · 1 with geometry · 1 projected and 0 unresolved.*Shared-strip fitted depths/s);
  assert.equal(candidateButton('Inspect peak contributors').hidden,true);
  assert.equal(candidateButton('Run 3D range analysis').parentElement.parentElement.hidden,true);
  topologyChoice.value='two-by-two';topologyChoice.onchange();
  assert.equal(candidateButton('Inspect peak contributors').hidden,false);
  get('gegi-candidate-shared-strip').checked=false;
  get('gegi-candidate-compatibility').checked=false;
  get('gegi-candidate-lateral-calibration').value='';
  // Explicit selections reuse a sealed source map and count original events once.
  run(`const selectedMapRow={analysis_id:'candidate-imaging-selected.json.gz',analysis_sha256:'3'.repeat(64),
      scope:'explicit_selected_candidates',z_mm:40,plane_prior:'uniform-area',selected_candidates:3,selected_original_trigger_ids:[6,9,43]};
    const selectedMapReply={...candidateMapReply,shared_strip_plane:undefined,analysis_id:selectedMapRow.analysis_id,
      analysis_sha256:selectedMapRow.analysis_sha256,original_trigger_ids:[6,9,43],
      selection:{...candidateMapReply.selection,selected_triggers:3,source_population:candidateMapReply.selection},
      candidate_analysis:{...candidateMapReply.candidate_analysis,scope:'explicit_selected_candidates',selected_candidates:3,
        selected_original_trigger_ids:[6,9,43],source_two_strip_candidates:3822},
      event_contributions:[{original_trigger_id:6,energy_keV:662,reconstruction_method:'saved_waveform_fit',projected_mass:0.5,unresolved_mass:0.5,hypotheses:2},
        {original_trigger_id:9,energy_keV:1173.25,reconstruction_method:'native_refined',projected_mass:1,unresolved_mass:0,hypotheses:24},
        {original_trigger_id:43,energy_keV:1332.5,reconstruction_method:'saved_waveform_fit',projected_mass:0,unresolved_mass:1,hypotheses:0}]};
    const selectedMapJob={...candidateMapJob,analysis_maps:[candidateMapRow,candidatePartialRow,selectedMapRow]};
    const selectedContributionReply={...contributionReply,analysis_id:selectedMapRow.analysis_id,analysis_sha256:selectedMapRow.analysis_sha256,
      items:[{original_trigger_id:9,energy_keV:1173.25,peak_cell_share:1,reconstruction_method:'native_refined',
        pairings:[{index:0,alternative_index:0,node_index:11,cells:[[5,24],[8,27]],waveform_fit_status:'fitted',orders:[{order:[0,1],peak_cell_mass:0.5}]}]}]};
    const candidateApiBeforeSelected=api;
    let selectedApiCalls=[];
    api=async(path,data)=>{selectedApiCalls.push([path,data]);
      if(path.endsWith('/analyze'))return {status:'completed',reused:true,...selectedMapRow};
      if(path.includes('/state?'))return selectedMapJob;
      if(path.includes('/contributors?'))return selectedContributionReply;
      if(path.includes('candidate-imaging-selected'))return selectedMapReply;
      return candidateApiBeforeSelected(path,data);};`);
  get('gegi-candidate-map').value='candidate-imaging.json.gz';
  get('gegi-candidate-selected-source').value='map';
  get('gegi-candidate-selected-ids').value='43, 6 9';get('gegi-candidate-selected-ids').oninput();
  assert.match(get('gegi-candidate-selected-status').textContent,/3 original candidates selected/);
  assert.equal(get('gegi-candidate-analyze-selected').disabled,false);
  get('gegi-candidate-compatibility').checked=true;get('gegi-candidate-shared-strip').checked=true;get('gegi-candidate-lateral-calibration').value='external-lateral';
  await get('gegi-candidate-analyze-selected').onclick();
  assert.deepEqual(JSON.parse(run("JSON.stringify(selectedApiCalls.find(([path])=>path.endsWith('/analyze')))")),
    ['/api/workflow/gegi-candidates/analyze',{name:'candidate-map',report_sha256:'e'.repeat(64),calibration_id:'external-calibration',
      plane_prior:'uniform-area',selected_original_trigger_ids:[6,9,43],source_analysis_id:'candidate-imaging.json.gz',
      source_analysis_sha256:'1'.repeat(64),z_mm:40,extent_mm:120,step_mm:4,sigma_deg:5}]);
  assert.equal(get('gegi-candidate-map').value,'candidate-imaging-selected.json.gz');
  assert.match(get('gegi-candidate-map').children.at(-1).textContent,/Selected original candidates · IDs 6, 9, 43 · z = 40 mm/);
  assert.match(get('gegi-candidate-analysis-status').textContent,/Selected analysis · 3 original candidates · source map has 3822 two-strip candidates/);
  assert.match(candidateMapText(),/Selected directional compatibility map.*3 selected original candidates/);
  assert.match(candidateMapText(),/Source population: 4 qualified triggers · 3 measured energies · 2 two-strip candidates/);
  assert.match(candidateMapText(),/Source probability and position uncertainty are uncalibrated/);
  assert.match(candidateMapText(),/Selected original event contributions.*6 662 Saved waveform fit 0\.5 0\.5.*9 1173\.25 Native refinement 1 0.*43 1332\.5 Saved waveform fit 0 1/);
  assert.match(candidateMapText(),/"hypotheses": 24/);
  assert.ok(candidateButton('Inspect peak contributors'));
  await candidateButton('Inspect peak contributors').onclick();
  assert.match(candidateMapText(),/Trigger 9 · 1173\.25 keV.*Alternative 1 · position sample 12 · electrodes \(5, 24\) and \(8, 27\) · fitted · order 1 → 2/);
  assert.doesNotMatch(candidateMapText(),/Pair 0 · electrodes/);
  assert.equal(candidateButton('Run 3D range analysis'),undefined);
  await get('gegi-candidate-open-map').onclick();
  assert.equal(run("selectedApiCalls.filter(([path])=>path.endsWith('/analyze')).length"),1);
  await get('gegi-candidate-analyze-selected').onclick();
  assert.match(get('gegi-candidate-selected-status').textContent,/Choose an original acquisition map/);
  assert.equal(run("selectedApiCalls.filter(([path])=>path.endsWith('/analyze')).length"),1);
  get('gegi-candidate-map').value='candidate-imaging.json.gz';
  for(const ids of ['6 6','0','1.5','x']){
    get('gegi-candidate-selected-ids').value=ids;await get('gegi-candidate-analyze-selected').onclick();
    assert.equal(run("selectedApiCalls.filter(([path])=>path.endsWith('/analyze')).length"),1);
  }
  assert.match(get('gegi-candidate-selected-status').textContent,/decimal integer/);
  // A shared-strip-only original ID remains selectable even with no primary 2x2 rows.
  run(`const selectedSharedReply={...selectedMapReply,original_trigger_ids:[4],selection:{...selectedMapReply.selection,selected_triggers:1},
      candidate_analysis:{...selectedMapReply.candidate_analysis,selected_candidates:1,selected_original_trigger_ids:[4],source_two_strip_candidates:0},
      event_contributions:[{original_trigger_id:4,energy_keV:661.657,reconstruction_method:'native_refined',projected_mass:1,unresolved_mass:0,hypotheses:24}]};
    api=async(path,data)=>{selectedApiCalls.push([path,data]);
      if(path.endsWith('/analyze'))return {status:'running',reused:false,...selectedMapRow};
      if(path.includes('/state?'))return {...selectedMapJob,analysis:{status:'completed',analysis_id:selectedMapRow.analysis_id}};
      return selectedSharedReply;};`);
  get('gegi-candidate-selected-ids').value='4';get('gegi-candidate-selected-ids').oninput();
  await get('gegi-candidate-analyze-selected').onclick();await run('Promise.resolve()');
  assert.match(get('gegi-candidate-analysis-status').textContent,/Selected analysis · 1 original candidates · source map has 0 two-strip candidates/);
  assert.match(candidateMapText(),/4 661\.657 Native refinement 1 0/);
  assert.equal(run('candidateSelectedAnalysis'),null);
  // A completed acquisition needs no base map when its original IDs have sealed interactions.
  run(`const directMapRow={...selectedMapRow,analysis_id:'candidate-imaging-selected-direct.json.gz',analysis_sha256:'4'.repeat(64),selected_original_trigger_ids:[26,30,31]};
    const directMapRows=[directMapRow,...[26,30,31].map(id=>({...directMapRow,analysis_id:'candidate-imaging-selected-'+id+'.json.gz',selected_candidates:1,selected_original_trigger_ids:[id]}))];
    const directMapReply={...selectedMapReply,analysis_id:directMapRow.analysis_id,analysis_sha256:directMapRow.analysis_sha256,
      original_trigger_ids:[26,30,31],candidate_analysis:{...selectedMapReply.candidate_analysis,
        source_mode:'sealed_interactions_only',source_analysis_id:null,source_analysis_sha256:null,
        selected_original_trigger_ids:[26,30,31],source_two_strip_candidates:0,
        source_census:{initial_parents:1000,initial_daughter_decays:70,native_unavailable_groups:2}},
      event_contributions:[{original_trigger_id:26,energy_keV:960,reconstruction_method:'native_refined',fit_status:'fitted',projected_mass:1,unresolved_mass:0,hypotheses:24},
        {original_trigger_id:30,energy_keV:1200,reconstruction_method:'native_refined',fit_status:'unknown_model_incompatible',projected_mass:0,unresolved_mass:1,hypotheses:0},
        {original_trigger_id:31,energy_keV:680,reconstruction_method:'native_refined',fit_status:'fitted',projected_mass:1,unresolved_mass:0,hypotheses:24}]};
    const directJob={...candidateMapJob,analysis_maps:[]};let directCalls=[];
    showCandidateJob(directJob);
    api=async(path,data)=>{directCalls.push([path,data]);
      if(path.endsWith('/analyze'))return {status:'completed',reused:true,...directMapRow};
      if(path.includes('/state?'))return {...directJob,analysis_maps:directMapRows};
      if(path.includes('candidate-imaging-selected-direct'))return directMapReply;
      return candidateApiBeforeSelected(path,data);};`);
  assert.equal(get('gegi-candidate-map').value,'');
  get('gegi-candidate-selected-source').value='interactions';
  get('gegi-candidate-selected-ids').value='31, 26 30';get('gegi-candidate-selected-source').onchange();
  assert.equal(get('gegi-candidate-analyze-selected').disabled,false);
  assert.match(get('gegi-candidate-selected-status').textContent,/saved interaction results; unknown results remain unresolved/);
  await get('gegi-candidate-analyze-selected').onclick();
  assert.deepEqual(JSON.parse(run("JSON.stringify(directCalls.find(([path])=>path.endsWith('/analyze'))[1])")),
    {name:'candidate-map',report_sha256:'e'.repeat(64),calibration_id:'external-calibration',plane_prior:'uniform-area',
      selected_original_trigger_ids:[26,30,31],source_analysis_id:null,source_analysis_sha256:null,
      z_mm:40,extent_mm:120,step_mm:4,sigma_deg:5});
  assert.match(get('gegi-candidate-analysis-status').textContent,/Selected analysis · 3 original candidates · saved interaction results/);
  assert.doesNotMatch(get('gegi-candidate-analysis-status').textContent,/source map/);
  assert.deepEqual(get('gegi-candidate-map').children.slice(1).map(option=>option.textContent),
    ['26, 30, 31','26','30','31'].map(ids=>'Selected original candidates · IDs '+ids+' · z = 40 mm · uniform-area'));
  assert.match(candidateMapText(),/Native groups unavailable: 2\./);
  assert.match(candidateMapText(),/26 960 Native refinement 1 0.*30 1200 Native refinement · unknown model incompatible 0 1.*31 680 Native refinement 1 0/);
  assert.ok(candidateButton('Open trigger 30 waveforms'));
  assert.equal(candidateButton('Run 3D range analysis'),undefined);
  await get('gegi-candidate-open-map').onclick();
  assert.equal(run("directCalls.filter(([path])=>path.endsWith('/analyze')).length"),1);
  run('delete directMapReply.candidate_analysis.source_census.native_unavailable_groups');
  await get('gegi-candidate-open-map').onclick();
  assert.match(candidateMapText(),/Native groups unavailable: not recorded in this saved result\./);
  assert.doesNotMatch(candidateMapText(),/Native groups unavailable: undefined/);
  // A selected map remains a viewable result and never becomes a base map.
  get('gegi-candidate-selected-source').value='map';get('gegi-candidate-selected-source').onchange();
  assert.equal(get('gegi-candidate-analyze-selected').disabled,true);
  await get('gegi-candidate-analyze-selected').onclick();
  assert.equal(run("directCalls.filter(([path])=>path.endsWith('/analyze')).length"),1);
  get('gegi-candidate-selected-source').value='interactions';get('gegi-candidate-selected-source').onchange();
  assert.equal(get('gegi-candidate-analyze-selected').disabled,false);
  run(`api=async(path,data)=>{if(path.endsWith('/analyze'))throw Error('Original trigger31 needs a sealed matching interaction reconstruction. Reconstruct interactions for that original ID, then build the map again.');return candidateApiBeforeSelected(path,data);};`);
  await get('gegi-candidate-analyze-selected').onclick();
  assert.match(get('gegi-candidate-selected-status').textContent,/trigger31.*Reconstruct interactions.*build the map again/);
  run('showCandidateJob(candidateMapJob)');
  run('api=candidateApiBeforeSelected');
  get('gegi-candidate-selected-ids').value='';
  get('gegi-candidate-compatibility').checked=false;get('gegi-candidate-shared-strip').checked=false;get('gegi-candidate-lateral-calibration').value='';
  console.log('Selected candidate maps: explicit saved-interaction/default or original-map source, no-base26/30/31 request, retained unknown status, selected-map reuse refusal, exact source/IDs, per-event units, saved reopen and missing-result next step passed; mocked API only.');
  get('gegi-candidate-map').value='candidate-imaging-prefix.json.gz';get('gegi-candidate-map').onchange();
  await get('gegi-candidate-open-map').onclick();
  assert.match(get('gegi-candidate-analysis-status').textContent,/Partial analysis · 1 of 2/);
  assert.match(candidateMapText(),/Partial source-plane analysis/);
  assert.equal(candidateButton('Run 3D range analysis'),undefined);
  run(`api=async()=>({...candidatePartialReply,analysis_sha256:'f'.repeat(64)});`);
  await get('gegi-candidate-open-map').onclick();
  assert.match(get('gegi-candidate-analysis-status').textContent,/identities differ/);
  assert.equal(get('gegi-candidate-map-view').children.length,0);
  run(`let resolveCandidatePlane;api=()=>new Promise(resolve=>resolveCandidatePlane=resolve);`);
  const lateCandidatePlane=get('gegi-candidate-open-map').onclick();
  get('gegi-candidate-job').value='';get('gegi-candidate-job').onchange();
  assert.equal(get('gegi-candidate-imaging').hidden,true);
  run('resolveCandidatePlane(candidatePartialReply)');await lateCandidatePlane;
  assert.equal(get('gegi-candidate-map-view').children.length,0);
  console.log('Candidate imaging: imported calibration, full default recipe, matching saved-map reuse, source/unknown census, original IDs, partial labels, existing map renderer and stale identity guards passed; mocked saved-data analysis only.');
  console.log('Pre-run storage planning uses current source settings, clears stale estimates, separates one shared cache and unmeasured scratch, and explains startup daughters and delayed groups.');
  // Student navigation and copies operate on the exact saved selection. Polls
  // may refresh the selected receipt without changing the page or next setup.
  run(`busy=false;active=false;savedGeGIJob=null;candidateJob=null;dualJob=null;
    const uiSelection={...angleImport,name:'student-original',angle_deg:30,electronics:{...angleImport.electronics,peak_gate_start_ns:100,peak_gate_end_ns:2000}};
    const uiJob={name:uiSelection.name,status:'completed',configuration_sha256:'2'.repeat(64),execution_contract:'serial_batches_v3',selection:uiSelection,stages:{},batching:{batch_cap:10000,batch_count:1},created_utc:'2026-11-24T12:00:00Z'};
    const uiState={busy:false,jobs:[uiJob,{...uiJob,name:'student-original-copy-01',configuration_sha256:'3'.repeat(64)}]};
    renderJobs(uiState);selectRun(uiJob);copyAsNewRun(uiJob);const copiedUI=config();
    api=async path=>path==='/api/workflow/state'?uiState:{gamma:{jobs:[]}};`);
  assert.equal(run('currentPage'),'new');assert.equal(get('page-new').hidden,false);assert.equal(get('run-detail').hidden,false);
  assert.equal(run('copiedUI.name'),'student-original-copy-02');
  assert.deepEqual(JSON.parse(run('JSON.stringify({...copiedUI,name:uiSelection.name})')),JSON.parse(run('JSON.stringify(uiSelection)')));
  const copiedBeforePoll=run('JSON.stringify(config())');await run('poll()');
  assert.equal(run('currentPage'),'new');assert.equal(run('JSON.stringify(config())'),copiedBeforePoll);
  assert.equal(get('runs').children.length,2);assert.ok(get('runs').children.every(row=>row.children.filter(child=>child.tagName==='button').length===2));
  assert.ok(get('runs').children.every(row=>row.children.find(child=>child.textContent==='Delete run').disabled));
  assert.ok(get('runs').children.every(row=>row.children.some(child=>child.textContent==='2026-11-24T12:00:00Z')));
  run(`copyAsNewRun({...gegiJob,selection:{...gegiSubmitted,source_position_mm:[1.25,-2.5,87.5],electronics:{...gegiSubmitted.electronics,peak_gate_start_ns:15,peak_gate_end_ns:350}}});`);
  assert.deepEqual(JSON.parse(run('JSON.stringify(config().source_position_mm)')),[1.25,-2.5,87.5]);
  assert.equal(run('config().electronics.peak_gate_start_ns'),15);assert.equal(run('config().electronics.peak_gate_end_ns'),350);
  assert.equal(run('config().seed'),run('gegiSubmitted.seed'));assert.equal(run('config().gamma_energy_keV'),run('gegiSubmitted.gamma_energy_keV'));
  run(`$('browse-catalog').checked=false;$('cryostat').value='lbnl_modular_nominal_v1';cryostatChanged();`);
  assert.ok(JSON.parse(run('JSON.stringify(detectorItems())')).every(item=>item.available===true&&(!item.assemblies||item.assemblies.includes('lbnl_modular_nominal_v1'))));
  get('browse-catalog').checked=true;get('browse-catalog').onchange();assert.equal(run('detectorItems().length'),run('catalog.detectors.length'));
  // A fresh student package has the canonical models but no machine-local
  // LBNL setup. Keep those models visible with an actionable setup route;
  // never replace the selected cryostat with the bundled GeGI connector.
  run(`const configuredStudentCatalog=catalog;
    const freshPendingModels=Array.from({length:16},(_,index)=>({id:index===0?'AK02':'pending-'+index,label:index===0?'AK02':'Pending '+index,
      available:false,block_code:'setup_required',setup_required:true,reason:'Download the pinned LBNL cryostat inputs using the setup guide.',
      assemblies:['lbnl_modular_nominal_v1'],sources:[],model:{contacts:[]}}));
    catalog={...catalog,setup_guide:'https://kunming-cn.github.io/END2END_Ge_Simulation/guide.html#setup-macos',
      detectors:[...freshPendingModels,configuredStudentCatalog.detectors.find(detector=>detector.id==='GeGI_3D')]};
    $('browse-catalog').checked=false;$('cryostat').value='lbnl_modular_nominal_v1';active=false;selectDetector('AK02');`);
  assert.equal(get('cryostat').value,'lbnl_modular_nominal_v1');assert.equal(get('detector').value,'AK02');
  assert.equal(get('detector').children.length,16);assert.ok(get('detector').children.every(option=>option.textContent.endsWith('Setup required')));
  assert.equal(get('source').children[0].textContent,'Available after setup');assert.equal(get('pose').children[0].textContent,'Available after setup');
  assert.equal(get('setup-required').hidden,false);assert.equal(get('model-panel').hidden,false);
  assert.match(get('model-capability').textContent,/Setup required on this computer/);assert.match(get('run-readiness').textContent,/Complete setup/);
  assert.equal(get('setup-required-guide').href,run('catalog.setup_guide'));assert.equal(get('guide').href,run('catalog.setup_guide'));
  assert.match(get('model-capability-details').textContent,/pinned LBNL cryostat inputs/);
  for(const id of ['start','check','save','source','pose'])assert.equal(get(id).disabled,true,id);
  run(`const freshSetupCalls=[];api=async path=>{freshSetupCalls.push(path);if(path==='/api/workflow/setup')return{checks:[{available:false,label:'LBNL cryostat setup'}],note:'Follow the setup guide.'};throw Error('Unexpected fresh-package action '+path);};`);
  await get('setup-required-help').onclick();assert.equal(run('currentPage'),'new');assert.match(get('setup-notice').textContent,/Missing: LBNL cryostat setup/);
  await get('start').onclick();assert.deepEqual(JSON.parse(run('JSON.stringify(freshSetupCalls)')),['/api/workflow/setup']);
  get('cryostat').value='gegi_cryostat_v1';run('cryostatChanged();');
  assert.equal(get('detector').value,'GeGI_3D');assert.equal(get('setup-required').hidden,true);
  run(`catalog={...catalog,detectors:[{...freshPendingModels[0],available:true,block_code:null,setup_required:false,sources:['cs137_point_decay_v1']},...freshPendingModels.slice(1)]};
    $('cryostat').value='lbnl_modular_nominal_v1';selectDetector('not-in-catalog');`);
  assert.equal(get('detector').value,'AK02');assert.equal(get('detector').children.length,1);assert.equal(get('setup-required').hidden,true);assert.equal(get('start').disabled,false);
  run('catalog=configuredStudentCatalog;selectDetector("AK02");');
  console.log('Fresh student setup-required models remain visible; setup help and platform guide are reachable; missing setup cannot launch; installed cryostat filtering is unchanged.');
  run(`copyAsNewRun(uiJob);checked=null;const oneClickCalls=[];let oneClickJob;
    api=async(path,body)=>{oneClickCalls.push({path,body});if(path==='/api/workflow/check-batches')return{kind:'local_scenario_batch_execution_v3',schema_version:3,execution_enabled:true,check_id:'one-click',resolved:{selection:body.request.selection,batching:{batch_count:1}}};if(path==='/api/workflow/start'){oneClickJob={...uiJob,name:config().name,selection:config(),status:'dispatch_uncertain'};return oneClickJob;}if(path==='/api/workflow/state')return{busy:['dispatch_uncertain','running'].includes(oneClickJob.status),jobs:[...uiState.jobs,oneClickJob]};if(path==='/api/state')return{gamma:{jobs:[]}};throw Error('Unexpected student UI route '+path);};`);
  assert.equal(get('start').disabled,false);await get('start').onclick();
  assert.deepEqual(JSON.parse(run('JSON.stringify(oneClickCalls.slice(0,2).map(call=>call.path))')),['/api/workflow/check-batches','/api/workflow/start']);
  assert.equal(run('oneClickCalls[1].body.check_id'),'one-click');assert.equal(run('currentPage'),'runs');assert.equal(get('run-detail').hidden,false);
  // The launch reply can precede the worker receipt. Only that owned run-status
  // notice follows later state polls; genuine errors and other feedback stay.
  assert.match(get('notice').textContent,/Inspection required/);
  run(`renderJobs({busy:false,jobs:[{...oneClickJob,configuration_sha256:'f'.repeat(64),status:'completed'}]});`);
  assert.match(get('notice').textContent,/Inspection required/);
  run("oneClickJob={...oneClickJob,status:'running'};");await run('poll()');assert.match(get('notice').textContent,/: Running\.$/);
  run("oneClickJob={...oneClickJob,status:'completed'};");await run('poll()');assert.match(get('notice').textContent,/: Completed\.$/);
  const completedNoticeWrites=get('notice').textWrites;await run('poll()');assert.equal(get('notice').textWrites,completedNoticeWrites);
  run("notice('Inspection required: a different action failed.',true);oneClickJob={...oneClickJob,status:'stopped'};");await run('poll()');
  assert.equal(get('notice').textContent,'Inspection required: a different action failed.');assert.equal(get('notice').className,'notice error');
  run("notice('Configuration copied for another run.');oneClickJob={...oneClickJob,status:'completed'};");await run('poll()');
  assert.equal(get('notice').textContent,'Configuration copied for another run.');
  console.log('Launch inspection status follows matching run/configuration updates through completion; repeated polls retain text and unrelated errors or feedback.');
  run(`active=false;checked=null;oneClickCalls.length=0;api=async(path,body)=>{oneClickCalls.push({path,body});throw Error('Missing selected runtime');};controls();`);
  await get('start').onclick();assert.equal(run('oneClickCalls.length'),1);assert.equal(run('oneClickCalls[0].path'),'/api/workflow/check-batches');assert.match(get('notice').textContent,/Missing selected runtime/);
  // Search uses original global IDs to locate the right sealed batch and sparse
  // page. Missing zero-deposit IDs never create selectable records or waveforms.
  run(`const findJob={...uiJob,name:'find-events',selection:{...uiSelection,name:'find-events',primary_count:2000},batching:{batch_cap:1000,batch_count:2},batch_progress:{completed_batch_count:2},counts:{initial_primaries:2000,zero_deposit_primaries:1700,groups:0,accepted:0}};
    function findPage(batch,offset){const records=Array.from({length:Math.min(100,150-offset)},(_,index)=>{const local=2*(offset+index)+1;return{batch_index:batch,local_initial_id:local,global_initial_id:batch*1000+local,primary:{record_kind:'decay',event_id:local,deposited_energy_keV:1,pulse_count:0,zero_deposit:false},pulse_groups:[],truth:{steps:[{energy_keV:1}]}};});return{kind:'local_batch_event_page_v1',name:findJob.name,configuration_sha256:findJob.configuration_sha256,batch_index:batch,batch_offset:batch*1000,batch_primary_count:1000,offset,limit:100,pagination_kind:'stored_nonzero_events_v1',counts:{initial_primaries:1000,zero_deposit_primaries:850},available_record_count:150,nonzero_record_count:150,efficiency_denominator:1000,next_offset:offset+records.length<150?offset+records.length:null,records,traces:[],batch_sha256:'4'.repeat(64),response_summary_sha256:'5'.repeat(64),artifacts:[]};}
    showRun(findJob);result={job:findJob,records:[],traces:[],page:null,options:{spectrum_file:null}};const findCalls=[];
    api=async path=>{findCalls.push(path);const q=new URLSearchParams(path.split('?')[1]);return findPage(Number(q.get('batch')),Number(q.get('offset')));};$('event-find').value='1251';`);
  await get('event-find-button').onclick();assert.equal(get('event').value,'1251');assert.equal(get('batch-index').value,'1');assert.equal(get('page-offset').value,'100');assert.equal(run('findCalls.length'),2);
  assert.match(get('event-find-status').textContent,/Showing original event 1251/);assert.equal(run('result.records.length'),50);
  await get('previous-page').onclick();assert.equal(get('batch-index').value,'1');assert.equal(get('page-offset').value,'0');
  await get('previous-page').onclick();assert.equal(get('batch-index').value,'0');assert.equal(get('page-offset').value,'100');
  await get('next-page').onclick();assert.equal(get('batch-index').value,'1');assert.equal(get('page-offset').value,'0');
  await get('event-previous').onclick();assert.equal(get('event').value,'299');
  get('event-find').value='1251';await get('event-find-button').onclick();assert.equal(get('event').value,'1251');
  get('event-find').value='1250';await get('event-find-button').onclick();assert.match(get('event-find-status').textContent,/no saved nonzero-deposit record/);assert.equal(get('event').value,'1251');
  const beforeRangeCheck=run('findCalls.length');get('event-find').value='2000';await get('event-find-button').onclick();assert.match(get('event-find-status').textContent,/range from 0 to 1999/);assert.equal(run('findCalls.length'),beforeRangeCheck);
  run(`$('plots').replaceChildren(...Array.from({length:4},()=>node('figure')));showWaveformStage('current');showResultTab('events');`);
  assert.deepEqual(get('plots').children.map(figure=>figure.hidden),[true,false,true,true]);assert.equal(get('event').value,'1251');assert.equal(get('result-events').hidden,false);assert.equal(get('result-overview').hidden,true);
  get('result-tab-events').onkeydown({key:'ArrowRight',preventDefault(){}});assert.equal(run('resultTab'),'files');assert.equal(fixtureDocument.activeElement,get('result-tab-files'));
  run("showWaveformStage('all');showPage('help');renderJobs({busy:false,jobs:[findJob]});");assert.ok(get('plots').children.every(figure=>figure.hidden===false));assert.equal(run('currentPage'),'help');assert.equal(run('resultTab'),'files');assert.equal(run('waveformStage'),'all');
  // Crossing to another saved page keeps its available pulse-group waveform.
  run(`const beforeBoundaryPlots=loadPlots,boundaryPlotCalls=[];
    loadPlots=async(context,id,group)=>boundaryPlotCalls.push({id,group});
    api=async path=>{const q=new URLSearchParams(path.split('?')[1]),batch=Number(q.get('batch')),offset=Number(q.get('offset')),page=findPage(batch,offset);if(batch===1&&offset===0){page.records[0].primary.pulse_count=1;page.records[0].pulse_groups=[{record_kind:'pulse',event_id:1,group_id:0,origin_time_ns:100,deposited_energy_keV:1,final_induced_keV:1,readout:{trace:{}}}];}return page;};$('batch-index').value='0';$('page-offset').value='100';`);
  await run('loadBatchPage()');get('event').value='299';run('showEvent()');await get('event-next').onclick();
  assert.equal(get('event').value,'1001');assert.equal(get('group').value,'1');assert.match(get('event-identity').textContent,/pulse group 0/);
  assert.deepEqual(JSON.parse(run('JSON.stringify(boundaryPlotCalls.at(-1))')),{id:1001,group:0});run('loadPlots=beforeBoundaryPlots;');
  run("notice('Copied an earlier run.');");get('nav-help').onclick();assert.equal(get('notice').textContent,'');
  run("notice('A retained action error.',true);");get('nav-new').onclick();assert.equal(get('notice').textContent,'A retained action error.');
  run("notice('Copied an earlier run.');");fixtureDocument.querySelectorAll('[data-task-choice]').find(button=>button.dataset.taskChoice==='gegi').onclick();assert.equal(get('notice').textContent,'');assert.equal(run('currentTask'),'gegi');
  run(`api=async path=>{const q=new URLSearchParams(path.split('?')[1]),batch=Number(q.get('batch')),offset=Number(q.get('offset'));const page=findPage(batch,offset);return batch===0?{...page,records:[],available_record_count:0,nonzero_record_count:0,next_offset:null,counts:{initial_primaries:1000,zero_deposit_primaries:1000}}:page;};$('batch-index').value='0';$('page-offset').value='0';`);
  await run('loadBatchPage()');assert.equal(get('event').children.length,0);assert.equal(get('next-page').disabled,false);assert.equal(get('event-next').disabled,false);
  await get('next-page').onclick();assert.equal(get('batch-index').value,'1');assert.equal(get('event').value,'1001');
  // Candidate acquisitions and owned run results have separate detail views.
  // Returning restores only an already loaded result with the selected identity.
  run(`showRun(findJob);showResultTab('files');$('result').hidden=false;openRunList();openRunDetail('gegi');`);
  assert.equal(get('standard-run-detail').hidden,true);assert.equal(get('gegi-acquisition-detail').hidden,false);
  assert.equal(get('result').hidden,true);assert.equal(get('gegi-result').hidden,true);
  run('renderJobs({busy:false,jobs:[findJob]});');assert.equal(get('result').hidden,true);
  run('openRunDetail();');assert.equal(get('result').hidden,false);assert.equal(get('gegi-result').hidden,true);assert.equal(run('resultTab'),'files');
  run('showRun(gegiJob);gegiResult={job:gegiJob};openRunDetail();');assert.equal(get('result').hidden,true);assert.equal(get('gegi-result').hidden,false);
  run("openRunDetail('gegi');");assert.equal(get('result').hidden,true);assert.equal(get('gegi-result').hidden,true);
  run('openRunDetail();');assert.equal(get('result').hidden,true);assert.equal(get('gegi-result').hidden,false);
  run("showRun({...findJob,configuration_sha256:'6'.repeat(64)});openRunDetail();");assert.equal(get('result').hidden,true);assert.equal(get('gegi-result').hidden,true);
  // A saved-result read begun before switching to an acquisition may finish,
  // but its panel must stay hidden until the matching owned run is reopened.
  run(`const separatedReads=[],separatedJob={...uiJob,execution_contract:'legacy_v1'};artifact=(name,file)=>new Promise(resolve=>separatedReads.push({name,file,resolve}));
    resultOptionsRequest=async job=>({kind:'local_saved_result_options_v1',name:job.name,configuration_sha256:job.configuration_sha256,feature_export_present:false,acquisition_export_present:false,spectrum_file:null,spectrum_scope:null});`);
  const separatedResult=run('openResult(separatedJob)');run("openRunDetail('gegi');");
  run(`separatedReads.find(row=>row.file==='response/run.json').resolve({json:async()=>({cases:[],artifacts:{'summary.html':'7'.repeat(64)}})});
    separatedReads.find(row=>row.file==='COMPLETE.json').resolve({json:async()=>({configuration_sha256:uiJob.configuration_sha256,artifacts:{'response/summary.html':{sha256:'7'.repeat(64)}}})});`);
  await separatedResult;assert.equal(get('result').hidden,true);assert.equal(get('gegi-result').hidden,true);assert.equal(get('gegi-acquisition-detail').hidden,false);
  run('openRunDetail();');assert.equal(get('result').hidden,false);assert.equal(get('gegi-result').hidden,true);
  console.log('Candidate versus owned-run detail separation, matching cached-result restoration and late saved-result visibility regression passed.');
  // Run deletion uses only mocked storage APIs. No original folders or science
  // outputs are moved by these browser contracts.
  run(`let storageRuns=[{...uiJob,name:'disposable-standard',selection:{...uiJob.selection,name:'disposable-standard'},can_delete:true},
      {...uiJob,name:'active-standard',selection:{...uiJob.selection,name:'active-standard'},status:'running',can_delete:false,delete_reason:'A worker is active.'}];
    let storageCandidates=[{name:'disposable-candidate',status:'stopped',can_delete:true,analysis_maps:[]}],storageDeleted=[],storageCalls=[],storageConfirmations=[],storageAllow=false,storageHold=false,storageResolve,storageReject='';
    const storageOriginals=new Map();let storageNextID=1;
    confirm=message=>{storageConfirmations.push(message);return storageAllow;};
    api=async(path,body)=>{
      storageCalls.push({path,body});
      if(path==='/api/workflow/state')return{busy:false,jobs:storageRuns};
      if(path==='/api/state')return{gamma:{jobs:[]}};
      if(path==='/api/workflow/gegi-candidates/options')return{jobs:storageCandidates,calibrations:[]};
      if(path==='/api/workflow/trash'&&!body)return{entries:[...storageDeleted],busy:false};
      if(path==='/api/workflow/trash'){
        if(storageReject==='delete')throw Error('Shared input is still in use.');
        if(storageHold)await new Promise(resolve=>storageResolve=resolve);
        const list=body.kind==='workflow'?storageRuns:storageCandidates,original=list.find(job=>job.name===body.name);
        const entry={id:'trash-'+storageNextID++,kind:body.kind,name:body.name,deleted_utc:'2026-11-24T18:00:00Z',status:'trashed',can_restore:true};
        storageOriginals.set(entry.id,original);storageDeleted.push(entry);
        if(body.kind==='workflow')storageRuns=storageRuns.filter(job=>job.name!==body.name);else storageCandidates=storageCandidates.filter(job=>job.name!==body.name);
        return{entry};
      }
      if(path==='/api/workflow/trash/restore'){
        if(storageReject==='restore')throw Error('A run with this name already exists.');
        const entry=storageDeleted.find(item=>item.id===body.id),original=storageOriginals.get(body.id);
        if(entry.kind==='workflow')storageRuns.push(original);else storageCandidates.push(original);
        storageDeleted=storageDeleted.filter(item=>item.id!==body.id);return{restored:entry};
      }
      if(path==='/api/workflow/trash/empty'){
        if(storageReject==='empty')throw Error('Recycle-bin contents changed. Refresh and try again.');
        storageDeleted=storageDeleted.filter(entry=>!body.ids.includes(entry.id));return{deleted_ids:body.ids};
      }
      throw Error('Unexpected storage route '+path);
    };
    active=false;candidateBusy=false;trashServerBusy=false;renderJobs({busy:false,jobs:storageRuns});showRun(storageRuns[0]);
    result={job:storageRuns[0],records:[],traces:[]};$('result').hidden=false;$('plots').append(node('figure'));openRunDetail();`);
  const storageRow=name=>get('runs').children.find(row=>row.children[0].textContent===name);
  const storageDelete=name=>storageRow(name).children.find(child=>child.textContent==='Delete run');
  assert.equal(storageDelete('active-standard').disabled,true);assert.equal(storageDelete('active-standard').title,'A worker is active.');
  await run("deleteStoredRun('workflow',{...storageRuns[1],can_delete:true})");assert.equal(run('storageConfirmations.length'),0);
  assert.equal(run('storageCalls.length'),0);assert.ok(get('run-detail-content').children[0].children.some(child=>child.textContent==='Delete run'));
  await storageDelete('disposable-standard').click();assert.equal(run('storageCalls.length'),0);assert.match(run('storageConfirmations[0]'),/Move.*disposable-standard.*recycle bin/);
  run('storageAllow=true;storageHold=true;');const heldStorageDelete=storageDelete('disposable-standard').click();
  assert.equal(run('trashBusy'),true);assert.ok(get('runs').children.every(row=>row.children.find(child=>child.textContent==='Delete run').disabled));
  assert.equal(get('trash-empty').disabled,true);await storageDelete('disposable-standard').click();assert.equal(run('storageCalls.length'),1);
  run('storageResolve();');await heldStorageDelete;run('storageHold=false;');
  assert.equal(run('trashBusy'),false);assert.equal(storageRow('disposable-standard'),undefined);assert.equal(run('result'),null);assert.equal(get('plots').children.length,0);
  assert.equal(get('run-detail').hidden,true);assert.equal(get('run-list-panel').hidden,false);assert.equal(run('trashEntries[0].name'),'disposable-standard');
  assert.deepEqual(JSON.parse(run('JSON.stringify(storageCalls[0])')),{path:'/api/workflow/trash',body:{kind:'workflow',name:'disposable-standard'}});
  const restoreConfirmations=run('storageConfirmations.length');
  await get('trash-entries').children[0].children.find(child=>child.textContent==='Restore').click();
  assert.ok(storageRow('disposable-standard'));assert.equal(run('trashEntries.length'),0);assert.equal(run('storageConfirmations.length'),restoreConfirmations);
  assert.ok(run("storageCalls.some(call=>call.path==='/api/workflow/trash/restore'&&call.body.id==='trash-1')"));
  run(`$('gegi-candidate-job').value='disposable-candidate';showCandidateJob(storageCandidates[0]);openRunDetail('gegi');`);
  assert.equal(get('gegi-candidate-delete').disabled,false);await get('gegi-candidate-delete').click();
  assert.equal(run('candidateJob'),null);assert.equal(get('gegi-candidate-job').value,'');assert.equal(get('gegi-candidate-view').hidden,true);assert.equal(get('gegi-candidate-imaging').hidden,true);
  assert.equal(get('run-detail').hidden,true);assert.equal(get('gegi-candidate-summary').children.length,0);
  assert.equal(run('trashEntries[0].kind'),'candidate');
  await get('trash-entries').children[0].children.find(child=>child.textContent==='Restore').click();
  assert.ok(get('gegi-candidate-job').children.some(option=>option.value==='disposable-candidate'));
  await storageDelete('disposable-standard').click();
  run(`$('gegi-candidate-job').value='disposable-candidate';showCandidateJob(storageCandidates[0]);openRunDetail('gegi');`);await get('gegi-candidate-delete').click();
  assert.equal(run('trashEntries.length'),2);assert.equal(get('trash-empty').disabled,false);
  const beforeCancelledEmpty=run('storageCalls.length');run('storageAllow=false;');await get('trash-empty').click();
  assert.equal(run('storageCalls.length'),beforeCancelledEmpty);assert.match(run('storageConfirmations.at(-1)'),/Permanently delete 2 runs.*cannot be undone/);
  const emptyIDs=JSON.parse(run('JSON.stringify(trashEntries.map(entry=>entry.id))'));run('storageAllow=true;');await get('trash-empty').click();
  assert.deepEqual(JSON.parse(run("JSON.stringify(storageCalls.find(call=>call.path==='/api/workflow/trash/empty').body)")),{ids:emptyIDs,confirmation:'DELETE'});
  assert.equal(run('trashEntries.length'),0);assert.equal(get('trash-empty').disabled,true);assert.match(get('trash-entries').textContent,/empty/);
  run(`storageRuns.push({...uiJob,name:'refused-delete',selection:{...uiJob.selection,name:'refused-delete'},can_delete:true});renderJobs({busy:false,jobs:storageRuns});storageReject='delete';`);
  await storageDelete('refused-delete').click();assert.ok(storageRow('refused-delete'));assert.equal(storageDelete('refused-delete').disabled,false);
  assert.equal(run('trashBusy'),false);assert.match(get('notice').textContent,/Shared input is still in use/);assert.equal(get('notice').className,'notice error');
  run("storageReject='';");await storageDelete('refused-delete').click();run("storageReject='restore';");
  await get('trash-entries').children[0].children.find(child=>child.textContent==='Restore').click();
  assert.equal(run('trashEntries.length'),1);assert.match(get('notice').textContent,/name already exists/);assert.equal(run('trashBusy'),false);
  run("storageReject='empty';");await get('trash-empty').click();assert.equal(run('trashEntries.length'),1);assert.match(get('notice').textContent,/contents changed/);
  run(`storageReject='';storageDeleted.push({id:'failed-move',kind:'workflow',name:'retained-failure',status:'move_failed',can_restore:false,deleted_utc:'2026-11-24T18:10:00Z'});showTrash({entries:[...storageDeleted],busy:false});`);
  const failedTrash=get('trash-entries').children.find(row=>row.children[0].textContent==='retained-failure');
  assert.equal(failedTrash.children.find(child=>child.textContent==='Restore').disabled,true);
  assert.ok(failedTrash.children.some(child=>/Needs inspection.*retained/.test(child.textContent)));
  const beforeFailedRestore=run('storageCalls.length');await run("restoreStoredRun(storageDeleted.find(entry=>entry.id==='failed-move'))");
  assert.equal(run('storageCalls.length'),beforeFailedRestore);assert.equal(get('trash-empty').disabled,false);
  await get('trash-empty').click();
  assert.match(run('storageConfirmations.at(-1)'),/Permanently delete 1 run/);
  assert.ok(!JSON.parse(run("JSON.stringify(storageCalls.filter(call=>call.path==='/api/workflow/trash/empty').at(-1).body.ids)")).includes('failed-move'));
  assert.equal(run('trashEntries.length'),1);assert.equal(run('trashEntries[0].id'),'failed-move');assert.equal(get('trash-empty').disabled,true);
  const beforeFailureOnlyEmpty=run('storageCalls.length');await run('emptyRunTrash()');assert.equal(run('storageCalls.length'),beforeFailureOnlyEmpty);
  run(`storageDeleted.push({id:'interrupted-empty',kind:'workflow',name:'retry-empty',status:'purging',can_restore:false,can_empty:true,deleted_utc:'2026-11-24T18:15:00Z'});showTrash({entries:[...storageDeleted],busy:false});`);
  const interruptedEmpty=get('trash-entries').children.find(row=>row.children[0].textContent==='retry-empty');
  assert.equal(interruptedEmpty.children.find(child=>child.textContent==='Restore').disabled,true);
  assert.ok(interruptedEmpty.children.some(child=>/Emptying was interrupted.*retry/.test(child.textContent)));
  assert.equal(get('trash-empty').disabled,false);await get('trash-empty').click();
  assert.deepEqual(JSON.parse(run("JSON.stringify(storageCalls.filter(call=>call.path==='/api/workflow/trash/empty').at(-1).body)")),{ids:['interrupted-empty'],confirmation:'DELETE'});
  assert.equal(run('trashEntries.length'),1);assert.equal(run('trashEntries[0].id'),'failed-move');assert.equal(get('trash-empty').disabled,true);
  const beforeClosedTrash=run('storageCalls.length');get('run-trash').open=false;get('run-trash').ontoggle();assert.equal(run('storageCalls.length'),beforeClosedTrash);
  run("storageReject='';");get('run-trash').open=true;get('run-trash').ontoggle();await Promise.resolve();await Promise.resolve();
  assert.equal(run('storageCalls.at(-1).path'),'/api/workflow/trash');assert.equal(run('storageCalls.at(-1).body'),undefined);
  const beforeStoragePoll=run("storageCalls.filter(call=>call.path==='/api/workflow/trash'&&!call.body).length");await run('poll()');
  assert.equal(run("storageCalls.filter(call=>call.path==='/api/workflow/trash'&&!call.body).length"),beforeStoragePoll);
  console.log('Run storage: capability/activity refusal, recoverable workflow/candidate deletion, selected-result clearing, pending locks, restore, exact-count permanent confirmation/cancellation, error recovery and lazy trash reads passed.');
  // Prerequisites are visible in the main workflow. Startup runs one real API
  // request; explicit rechecks serialize and do not turn polling into probes.
  run(`const beforePrerequisitesAPI=api;let prerequisiteCalls=0,prerequisiteResolve,prerequisiteReject;
    api=(path,body)=>path==='/api/workflow/setup'?(prerequisiteCalls++,new Promise((resolve,reject)=>{prerequisiteResolve=resolve;prerequisiteReject=reject;})):beforePrerequisitesAPI(path,body);`);
  const heldPrerequisites=get('setup').click();assert.equal(get('setup').disabled,true);assert.match(get('setup-notice').textContent,/Checking installed tools/);
  assert.equal(get('prerequisites-list').children.length,0);await get('setup').click();await run('checkPrerequisites()');assert.equal(run('prerequisiteCalls'),1);
  run(`prerequisiteResolve({platform:'windows',guide_url:'/guide.html#setup',ready_for_config_check:false,checks:[],prerequisites:[
      {id:'python',label:'Windows Python',status:'ready',detail:'Configured Python found.',action:''},
      {id:'wsl',label:'WSL2 / Ubuntu',status:'missing',detail:'Ubuntu is not installed.',action:'Install Ubuntu 24.04, then run setup.'},
      {id:'julia',label:'Julia runtime',status:'mismatch',detail:'Found 1.12; required 1.13.0.',action:'Select the pinned Julia runtime.'},
      {id:'pixi',label:'Pixi',status:'unavailable',detail:'The version command could not be checked.',action:'Open the setup guide and recheck Pixi.'}]});`);await heldPrerequisites;
  assert.equal(get('setup').disabled,false);assert.match(get('prerequisites-platform').textContent,/Windows.*Python 3.10.*WSL2.*Pixi inside Ubuntu/);
  assert.match(get('setup-notice').textContent,/1 of 4 prerequisites ready.*3 items need attention/);assert.equal(get('prerequisites-details').open,true);
  assert.deepEqual(get('prerequisites-list').children.map(row=>row.children[1].children[0].textContent),['Ready','Missing','Version mismatch','Could not check']);
  assert.match(get('prerequisites-list').children[1].children[2].children[1].textContent,/Install Ubuntu 24.04/);
  assert.equal(get('guide').href,'/guide.html#setup');assert.equal(get('setup-required-guide').href,'/guide.html#setup');
  run('showSetupGuidance(currentDetector());');assert.equal(get('guide').href,'/guide.html#setup');
  const beforePrerequisitesPoll=run('prerequisiteCalls');await run('poll()');await run('poll()');assert.equal(run('prerequisiteCalls'),beforePrerequisitesPoll);
  run("showPage('help');");get('help-open-setup').onclick();assert.equal(run('currentPage'),'new');assert.equal(fixtureDocument.activeElement,get('setup'));
  const readyPrerequisites=get('setup').click();
  run(`prerequisiteResolve({platform:'macos',guide_url:'/guide.html#setup-macos',ready_for_config_check:true,checks:[],prerequisites:[{id:'pixi',label:'Native Pixi environment',status:'ready',detail:'Locked Python and simulation tools found.',action:''},{id:'julia',label:'Julia 1.13.0',status:'ready',detail:'Pinned environment found.',action:''}]});`);await readyPrerequisites;
  assert.match(get('prerequisites-platform').textContent,/macOS.*Apple Command Line Tools.*Setup.command/);assert.doesNotMatch(get('prerequisites-platform').textContent,/WSL/);
  assert.match(get('setup-notice').textContent,/All 2 required prerequisites are ready/);assert.equal(get('guide').href,'/guide.html#setup-macos');assert.equal(get('prerequisites-details').open,false);
  const optionalPrerequisites=get('setup').click();
  run(`prerequisiteResolve({platform:'windows',ready_for_config_check:true,checks:[],prerequisites:[
    {id:'numpy',label:'Host NumPy',required:true,status:'ready',detail:'Required module found.',action:''},
    {id:'host-analysis',label:'Host SciPy / h5py / PyYAML',required:false,status:'missing',detail:'Optional analysis packages are absent.',action:'Install only when using host analysis tools.'}]});`);await optionalPrerequisites;
  assert.match(get('setup-notice').textContent,/All 1 required prerequisites are ready.*1 optional tool is not ready/);
  assert.doesNotMatch(get('setup-notice').textContent,/needs attention|required before/);assert.equal(get('prerequisites-details').open,false);
  assert.doesNotMatch(get('prerequisites-platform').textContent,/with NumPy, SciPy/);
  const optionalDetails=get('prerequisites-list').children[1].children[0].children[0];
  assert.equal(optionalDetails.tagName,'details');assert.equal(optionalDetails.open,false);assert.match(optionalDetails.children[0].textContent,/Optional checks/);
  run(`showPrerequisites({platform:'windows',ready_for_config_check:true,prerequisites:[{id:'unknown',label:'Required runtime',required:true,status:'unrecognized'}]});`);
  assert.match(get('setup-notice').textContent,/0 of 1 prerequisites ready.*needs attention/);assert.equal(get('prerequisites-details').open,true);
  const failedPrerequisites=get('setup').click();run("prerequisiteReject(Error('Environment checker unavailable'));");await failedPrerequisites;
  assert.match(get('setup-notice').textContent,/Unable to check prerequisites.*Environment checker unavailable/);assert.doesNotMatch(get('setup-notice').textContent,/All .* ready/);
  assert.equal(get('prerequisites-list').children.length,0);assert.equal(get('setup').disabled,false);
  const emptyPrerequisites=get('setup').click();run('prerequisiteResolve({platform:"macos",prerequisites:[],checks:[]});');await emptyPrerequisites;
  assert.match(get('setup-notice').textContent,/full prerequisite list was not returned/);assert.doesNotMatch(get('setup-notice').textContent,/All .* ready/);
  assert.equal(startupFetches.filter(path=>path==='/api/workflow/setup').length,1);
  // A stdlib-only host can serve Control while catalog imports fail. Its
  // independent setup result must still explain the missing Python packages.
  const independentRequests=[];let independentSetupResolve;
  const independentContext=vm.createContext({document:fixtureDocument,DOMParser:Parser,
    location:{hash:'#fixture',pathname:'/'},sessionStorage:{getItem:()=>'',setItem:()=>{}},history:{replaceState:()=>{}},
    URL:{createObjectURL:()=> 'blob:fixture',revokeObjectURL:()=>{}},URLSearchParams,TextDecoder,Uint8Array,confirm:()=>true,
    fetch:path=>{independentRequests.push(path);return path==='/api/workflow/setup'?new Promise(resolve=>independentSetupResolve=resolve):Promise.resolve({ok:false,json:async()=>({error:"No module named 'numpy'"})});},setInterval:()=>{},setTimeout:()=>{}});
  vm.runInContext(fs.readFileSync(__dirname+'/focused_plots.js','utf8'),independentContext);
  vm.runInContext(fs.readFileSync(__dirname+'/local_workflow.js','utf8'),independentContext);
  for(let tick=0;tick<8;tick++)await Promise.resolve();
  assert.deepEqual(independentRequests,['/api/workflow/setup','/api/workflow/catalog']);assert.match(get('notice').textContent,/No module named 'numpy'/);
  assert.equal(get('setup').disabled,true);assert.equal(typeof get('help-open-setup').onclick,'function');
  independentSetupResolve({ok:true,json:async()=>({platform:'windows',guide_url:'/guide.html#setup',ready_for_config_check:false,checks:[],prerequisites:[
    {id:'host-science',label:'Python science packages',status:'missing',detail:"No module named 'numpy'",action:'Install NumPy, SciPy, h5py and PyYAML in the Python used by Control.'}]})});
  for(let tick=0;tick<8;tick++)await Promise.resolve();
  assert.equal(get('setup').disabled,false);assert.match(get('setup-notice').textContent,/0 of 1 prerequisites ready.*attention/);
  assert.equal(get('prerequisites-list').children[0].children[0].textContent,'Python science packages');
  assert.match(get('prerequisites-list').children[0].children[2].children[1].textContent,/Install NumPy.*Python used by Control/);
  assert.equal(get('guide').href,'/guide.html#setup');assert.equal(get('page-new').hidden,false);
  console.log('Visible startup prerequisites: one automatic independent request, serialized recheck, Windows/macOS details and local guide, exact statuses/actions, failure/empty non-readiness and no polling probes passed.');
  console.log('Student UI one-click check/start and failed-check refusal, exact angle/position/electronics copies, unique names, poll-stable pages, compact run rows, cryostat/catalog choices, cross-batch sparse-ID search and waveform/tab keyboard controls passed.');
})().catch(error=>{console.error(error);process.exitCode=1;});
