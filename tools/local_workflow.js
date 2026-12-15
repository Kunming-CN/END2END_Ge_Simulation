'use strict';
const $=id=>document.getElementById(id);
const token=location.hash.slice(1)||sessionStorage.getItem('ge-control-token')||'';
if(token)sessionStorage.setItem('ge-control-token',token);history.replaceState(null,'',location.pathname);
let catalog=null,checked=null,noticeIsCheckedPlan=false,busy=false,active=false,selectedJob=null,selectedRun=null,result=null,selectionVersion=0,resultGeneration=0,plotGeneration=0;
let modelPreviewGeneration=0,modelPreviewUrl=null,importGeneration=0,pageGeneration=0,pollGeneration=0,featureGeneration=0,acquisitionGeneration=0,resultOptionsGeneration=0,spectrumGeneration=0;
let gegiResult=null,gegiGeneration=0,gegiJourney=null,gegiEventGeneration=0,gegiImagingGeneration=0,gegiDigitalGeneration=0;
let savedGeGIOptions=null,savedGeGIJob=null,savedGeGIBusy=false,savedGeGIGeneration=0;
let dualLibraries=[],dualJob=null,dualBusy=false,dualGeneration=0;
let candidateJob=null,candidateBusy=false,candidateGeneration=0,candidateEventGeneration=0,candidateOffset=0,candidatePage=null;
let candidateEstimateGeneration=0;
let candidatePlaneGeneration=0,candidateRangeRefresh=null;
let candidateSelectedAnalysis=null;
let candidateReconstruction=null,candidateReconstructionGeneration=0,candidateReconstructionBusy=false,candidateReconstructionKey=null;
let candidateCalibrationOptions={centers:[],interactions:[]};
let sourceStudy=null,sourceStudyBusy=false,sourceStudyGeneration=0,sourceStudyOptionsGeneration=0,sourceStudyModels=[];
let sourceStudyEntries=[];
let sourceStudyConfiguration={acquisitions:[],prepared_inputs:[]};
let sourceStudyPreparation={acquisitions:[],calibrations:[],model_profiles:[]};
let sourceStudyBackgroundCases=[];
let sourceStudyParentSources=[];
let knownRuns=[],currentPage='new',currentTask='standard',runDetailKind='standard',resultTab='overview',waveformStage='charge',eventFindGeneration=0;
let runStatusNotice=null;
let trashEntries=[],trashBusy=false,trashServerBusy=false,trashGeneration=0,candidateOptionsGeneration=0;
let setupCheckPending=false,setupGuideUrl=null;
const continuationNames=new Map();
const pendingActions=new Map();
const stageNames={native_preparation:'Fields and injection calibration',geometry:'Geometry and source',radiation:'Radiation transport',event_ledger:'Event ledger',response:'Fields, charge, calibration and readout',results:'Verified results'};
const stateNames={dispatch_uncertain:'Inspection required',running:'Running',stop_requested:'Stop requested',stopped:'Stopped at stage boundary',completed:'Completed',completed_with_native_failures:'Completed with native failures',inspected_failure:'Inspected failure · preserved',verified_transport:'Verified transport · original failure preserved',launch_failed:'Not-launched failure · preserved'};
const labels={shaping_tau_us:['Shaping time','µs'],gain:['Shaper gain','V/V'],threshold_V:['Peak threshold','V'],adc_bits:['Peak ADC bits','bits'],adc_full_scale_V:['Peak ADC full scale','V'],feedback_capacitance_pF:['Feedback capacitance','pF'],feedback_tau_us:['Feedback decay','µs'],pole_zero_tau_us:['Pole-zero time','µs'],peak_policy:['Peak policy',''],peak_gate_start_ns:['Peak gate start','ns; blank = none'],peak_gate_end_ns:['Peak gate end','ns; blank = none']};
async function api(path,data){const r=await fetch(path,{method:data?'POST':'GET',headers:{'X-Control-Token':token,...(data?{'Content-Type':'application/json'}:{})},...(data?{body:JSON.stringify(data)}:{}),cache:'no-store'});const v=await r.json();if(!r.ok)throw Error(v.error||'Local action failed.');return v;}
function node(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
function showPage(page){
  currentPage=page;
  for(const panel of document.querySelectorAll('[data-page]'))panel.hidden=panel.dataset.page!==page;
  for(const button of document.querySelectorAll('[data-nav]'))button.setAttribute('aria-current',button.dataset.nav===page?'page':'false');
}
function showTask(task){
  currentTask=task;
  for(const panel of document.querySelectorAll('[data-task-panel]'))panel.hidden=panel.dataset.taskPanel!==task;
  for(const button of document.querySelectorAll('[data-task-choice]'))button.setAttribute('aria-pressed',String(button.dataset.taskChoice===task));
}
function openRunList(){
  showPage('runs');
  $('run-list-panel').hidden=false;
  $('run-detail').hidden=true;
  $('saved-analysis').hidden=true;
}
function openRunDetail(kind='standard'){
  runDetailKind=kind;
  showPage('runs');
  $('run-list-panel').hidden=true;
  $('run-detail').hidden=false;
  $('saved-analysis').hidden=true;
  $('standard-run-detail').hidden=kind!=='standard';
  $('gegi-acquisition-detail').hidden=kind!=='gegi';
  $('result').hidden=kind!=='standard'||result?.job.name!==selectedJob||result?.job.configuration_sha256!==selectedRun?.configuration_sha256;
  $('gegi-result').hidden=kind!=='standard'||gegiResult?.job.name!==selectedJob||gegiResult?.job.configuration_sha256!==selectedRun?.configuration_sha256;
}
function selectRun(job){
  showRun(job);
  renderJobs({busy:active,jobs:knownRuns});
  openRunDetail();
}
function uniqueRunName(base='simulation'){
  const stem=base.replace(/[^A-Za-z0-9_-]/g,'-').slice(0,40)||'simulation';
  const used=new Set(knownRuns.map(job=>job.name.toLowerCase()));
  let name=stem+'-01',suffix=1;
  while(used.has(name.toLowerCase()))name=stem+'-'+String(++suffix).padStart(2,'0');
  return name;
}
function initialCountLabel(selection){
  return ['mono_gamma_662_axis_v1','gegi_mono_gamma_v1'].includes(selection?.source)?'Incident photons':'Initial decays';
}
function showResultSummary(counts=result?.summaryCounts||result?.report?.counts||result?.job?.counts||{}){
  const selection=result?.job.selection||selectedRun?.selection;
  if(!selection)return;
  const initial=counts.initial_primaries??counts.initial_decays??selection.primary_count;
  const zero=counts.zero_deposit_primaries;
  const items=[
    [initialCountLabel(selection),initial],
    ['Zero deposition',zero],
    ['Nonzero deposition',counts.nonzero_primaries??(zero===undefined?undefined:initial-zero)],
    ['Pulse groups',counts.groups??counts.pulse_groups],
    ['Accepted readout',counts.accepted??counts.accepted_groups],
    ['Native failures',counts.native_failed_groups],
    ['Readout rejected',counts.readout_rejected],
    ['Saturated',counts.saturated??counts.saturated_groups]
  ];
  $('result-summary').replaceChildren(...featureMetrics(items.filter(([,value])=>value!==undefined)).children);
  $('event-find-status').textContent='Original event IDs: 0–'+(selection.primary_count-1)+'. Find opens the saved nonzero record, including other completed batches.';
}
function showResultTab(tab){
  resultTab=tab;
  for(const panel of document.querySelectorAll('[data-result-panel]'))panel.hidden=panel.dataset.resultPanel!==tab;
  for(const button of document.querySelectorAll('[data-result-tab]')){
    const selected=button.dataset.resultTab===tab;
    button.setAttribute('aria-selected',String(selected));
    button.tabIndex=selected?0:-1;
  }
  if(tab==='overview'&&result?.spectrum&&!$('spectrum-panel').hidden&&!$('spectrum-panel').open)$('spectrum-panel').open=true;
}
function showWaveformStage(stage=waveformStage){
  waveformStage=stage;
  let index=0;
  for(const figure of $('plots').children){
    if(figure.tagName.toLowerCase()!=='figure')continue;
    figure.dataset.waveformStage=['charge','current','preamp','shaper'][index++];
    figure.hidden=stage!=='all'&&figure.dataset.waveformStage!==stage;
  }
  for(const button of document.querySelectorAll('[data-waveform-stage]'))button.setAttribute('aria-pressed',String(button.dataset.waveformStage===stage));
}
function notice(text,error=false,checkedPlan=false){runStatusNotice=null;noticeIsCheckedPlan=checkedPlan;$('notice').textContent=text;$('notice').className='notice '+(error?'error':'okay');}
function showRunStatusNotice(job){
  notice('Run '+job.name+': '+(stateNames[job.status]||job.status)+'.');
  runStatusNotice={name:job.name,configuration_sha256:job.configuration_sha256,status:job.status};
}
function canDeleteRun(job){
  return job?.can_delete===true&&!trashBusy&&!busy&&!candidateBusy&&!candidateReconstructionBusy&&
    !['running','stop_requested'].includes(job.status)&&job.analysis?.status!=='running'&&job.range_analysis?.status!=='running'&&
    !['running','stop_requested'].includes(job.reconstruction?.status);
}
function deleteRunButton(job,kind='workflow'){
  const button=action('Delete run',()=>deleteStoredRun(kind,job),'delete-run',false);
  button.className='danger';button.runActionBlocked=!canDeleteRun(job);
  button.title=job.delete_reason||'Move this run to the recycle bin. It can be restored.';
  return button;
}
function canEmptyTrashEntry(entry){return entry.can_empty??(entry.status==='trashed');}
function renderTrash(){
  $('run-trash-summary').textContent='Recycle bin ('+trashEntries.length+')';
  const blocked=trashBusy||busy||candidateBusy||active||trashServerBusy,cards=[];
  for(const entry of trashEntries){
    const card=runKey(node('div',undefined,'run'),'trash:'+entry.id);
    const restore=action('Restore',()=>restoreStoredRun(entry),'restore',false);
    restore.runActionBlocked=blocked||entry.can_restore===false;
    card.append(node('strong',entry.name),node('p',(entry.kind==='candidate'?'GeGI acquisition':'Detector simulation')+' · deleted '+entry.deleted_utc,'muted'),restore);
    if(entry.status==='purging')card.append(node('p','Emptying was interrupted. Empty the recycle bin again to retry.','error'));
    else if(entry.status&&entry.status!=='trashed')card.append(node('p','Needs inspection · deletion is incomplete. Data has been retained.','error'));
    bindRunActions(card);cards.push(card);
  }
  syncRunList($('trash-entries'),cards,'The recycle bin is empty.');
  $('trash-refresh').disabled=trashBusy;
  $('trash-empty').disabled=blocked||!trashEntries.some(canEmptyTrashEntry);
}
function showTrash(reply){
  trashEntries=reply.entries;trashServerBusy=reply.busy===true;renderTrash();
  $('trash-status').textContent=trashServerBusy?'Run management is busy. Refresh after the active work finishes.':'';
}
async function refreshTrash(){
  const generation=++trashGeneration;
  try{const reply=await api('/api/workflow/trash');if(generation===trashGeneration)showTrash(reply);}
  catch(e){if(generation===trashGeneration){$('trash-status').textContent=e.message;notice(e.message,true);}}
}
function clearDeletedSelection(kind,name){
  if(kind==='workflow')knownRuns=knownRuns.filter(job=>job.name!==name);
  if(kind==='workflow'&&selectedJob===name){
    ++resultGeneration;++plotGeneration;++pageGeneration;++eventFindGeneration;
    resetResultOptions();resetGeGIResult();result=null;selectedJob=null;selectedRun=null;
    clearSavedSelection();$('plots').replaceChildren();$('saved-artifacts').replaceChildren();$('result').hidden=true;
    $('selected').textContent='No run selected. Open a run from My runs.';$('run-plan').textContent='No run selected.';$('log-view').hidden=true;
    if(runDetailKind==='standard')openRunList();
  }
  if(kind==='candidate'&&candidateJob?.name===name){
    const select=$('gegi-candidate-job');
    options('gegi-candidate-job',Array.from(select.children).filter(option=>option.value!==name).map(option=>({id:option.value,label:option.textContent})));
    $('gegi-candidate-job').value='';clearCandidateSelection();
    if(runDetailKind==='gegi')openRunList();
  }
}
async function refreshStorageViews(){
  const generation=++pollGeneration,candidateVersion=++candidateOptionsGeneration,trashVersion=++trashGeneration;
  const [state,candidates,deleted]=await Promise.all([
    api('/api/workflow/state'),api('/api/workflow/gegi-candidates/options'),api('/api/workflow/trash')
  ]);
  if(generation===pollGeneration)renderJobs(state);
  if(candidateVersion===candidateOptionsGeneration)showCandidateOptions(candidates);
  if(trashVersion===trashGeneration)showTrash(deleted);
}
async function mutateStoredRuns(path,request,success,afterChange=()=>{}){
  if(trashBusy||candidateBusy)return;
  trashBusy=true;renderJobs({busy:active,jobs:knownRuns});renderTrash();
  let changed=false;
  try{
    const reply=await api(path,request);changed=true;afterChange(reply);
    await refreshStorageViews();notice(success);
  }catch(e){
    const message=(changed?success+' Refresh failed: ':'')+e.message;
    $('trash-status').textContent=message;notice(message,true);
  }finally{
    trashBusy=false;renderJobs({busy:active,jobs:knownRuns});renderTrash();
  }
}
async function deleteStoredRun(kind,job){
  if(!canDeleteRun(job))return;
  if(!confirm('Move "'+job.name+'" to the recycle bin? You can restore it later.'))return;
  return mutateStoredRuns('/api/workflow/trash',{kind,name:job.name},'Moved '+job.name+' to the recycle bin.',reply=>{
    trashEntries.push(reply.entry);clearDeletedSelection(kind,job.name);
  });
}
async function restoreStoredRun(entry){
  if(trashBusy||busy||candidateBusy||active||trashServerBusy||entry.can_restore===false)return;
  return mutateStoredRuns('/api/workflow/trash/restore',{id:entry.id},'Restored '+entry.name+'.',()=>{trashEntries=trashEntries.filter(item=>item.id!==entry.id);});
}
async function emptyRunTrash(){
  if(trashBusy||busy||candidateBusy||active||trashServerBusy)return;
  const ids=trashEntries.filter(canEmptyTrashEntry).map(entry=>entry.id),count=ids.length;
  if(!count)return;
  if(!confirm('Permanently delete '+count+' '+(count===1?'run':'runs')+' from the recycle bin? This cannot be undone.'))return;
  return mutateStoredRuns('/api/workflow/trash/empty',{ids,confirmation:'DELETE'},'Permanently deleted '+count+' '+(count===1?'run.':'runs.'),()=>{trashEntries=trashEntries.filter(entry=>!ids.includes(entry.id));});
}
function options(id,items,inspection=false){const s=$(id);s.replaceChildren();for(const item of items){const suffix=inspection?(item.available?' · Compute supported':item.block_code==='setup_required'?' · Setup required':item.block_code==='cryostat_size'?' · Needs larger cryostat':' · View only'):item.available===false?' · '+item.reason:'';const o=node('option',item.label+suffix);o.value=item.id;o.disabled=!inspection&&item.available===false;s.append(o);}}
function detectorFits(d,cryostat=$('cryostat').value){return !d?.assemblies?.length?cryostat!=='gegi_cryostat_v1':d.assemblies.includes(cryostat);}
function setupRequired(detector=currentDetector()){
  return detector?.block_code==='setup_required'&&detectorFits(detector);
}
function showSetupGuidance(detector){
  $('setup-required').hidden=!setupRequired(detector);
  updateSetupGuide();
}
function updateSetupGuide(){
  const url=setupGuideUrl||catalog?.setup_guide;
  if(url){
    $('guide').href=url;
    $('setup-required-guide').href=url;
  }
}
function openPrerequisites(){
  showPage('new');$('prerequisites-panel').scrollIntoView({behavior:'smooth'});$('setup').focus();
}
function showPrerequisites(reply){
  const platform=reply.platform;
  $('prerequisites-platform').textContent=platform==='windows'?
    'Windows: Python 3.10+ with NumPy; Juliaup; WSL2 with Ubuntu 24.04; and Pixi inside Ubuntu. Optional host analysis tools are listed separately.':platform==='macos'?
    'macOS: Juliaup, Pixi and Apple Command Line Tools. Setup.command prepares the locked Python, science packages and simulation environments.':
    'The checks below inspect the installed tools, pinned simulation environments and required model inputs on this computer.';
  if(reply.guide_url){setupGuideUrl=reply.guide_url;updateSetupGuide();}
  const complete=Array.isArray(reply.prerequisites)&&reply.prerequisites.length>0;
  const items=complete?reply.prerequisites:(reply.checks||[]).map((item,index)=>({id:'legacy-'+index,label:item.label,status:item.available?'ready':'missing',detail:item.detail||'',action:''}));
  const statuses={ready:'Ready',missing:'Missing',mismatch:'Version mismatch',unavailable:'Could not check'};
  let ready=0,optionalUnready=0;
  const requiredCount=items.filter(item=>item.required!==false).length,rows=[],optionalRows=[];
  for(const item of items){
    const status=Object.hasOwn(statuses,item.status)?item.status:'unavailable';
    if(item.required!==false&&status==='ready')ready++;
    if(item.required===false&&status!=='ready')optionalUnready++;
    const row=node('tr'),label=node('th',item.label),state=node('td'),description=node('td');
    label.setAttribute('scope','row');state.append(node('span',statuses[status],'prerequisite-status '+status));
    if(item.detail)description.append(node('p',item.detail));
    if(item.action&&status!=='ready')description.append(node('p',item.action));
    row.append(label,state,description);(item.required===false?optionalRows:rows).push(row);
  }
  if(optionalRows.length){
    const row=node('tr'),cell=node('td'),details=node('details'),table=node('table',undefined,'prerequisites-table'),body=node('tbody');
    cell.setAttribute('colspan','3');table.setAttribute('aria-label','Optional checks');
    body.append(...optionalRows);table.append(body);details.append(node('summary','Optional checks ('+optionalRows.length+')'),table);
    cell.append(details);row.append(cell);rows.push(row);
  }
  $('prerequisites-list').replaceChildren(...rows);
  if(!complete||!requiredCount){
    const legacy=(reply.checks||[]).map(item=>(item.available?'✓ ':'Missing: ')+item.label).join(' · ');
    $('setup-notice').textContent=(legacy?legacy+'. ':'')+'The full prerequisite list was not returned. Open the setup guide and recheck after updating Control.';
    $('prerequisites-details').open=true;
  }else if(ready===requiredCount&&reply.ready_for_config_check!==false){
    $('setup-notice').textContent='All '+requiredCount+' required prerequisites are ready. Start simulation also checks the selected run.'+
      (optionalUnready?' '+optionalUnready+' optional '+(optionalUnready===1?'tool is':'tools are')+' not ready.':'');
    $('prerequisites-details').open=false;
  }else{
    const unresolved=requiredCount-ready;
    $('setup-notice').textContent=ready+' of '+requiredCount+' prerequisites ready. '+(unresolved?
      unresolved+' '+(unresolved===1?'item needs':'items need')+' attention; follow the steps below.':'Additional setup is required before a simulation configuration can be checked.');
    $('prerequisites-details').open=true;
  }
  $('setup-record').textContent=JSON.stringify(reply,null,2);
}
async function checkPrerequisites(){
  if(setupCheckPending)return;
  setupCheckPending=true;$('setup').disabled=true;$('setup').textContent='Checking prerequisites…';
  $('setup-notice').textContent='Checking installed tools, simulation environments and required model inputs…';
  $('prerequisites-list').replaceChildren();$('setup-record').textContent='Check in progress.';
  try{showPrerequisites(await api('/api/workflow/setup'));}
  catch(e){
    $('setup-notice').textContent='Unable to check prerequisites: '+e.message+' Recheck or open the full setup guide.';
    $('setup-record').textContent=e.message;$('prerequisites-details').open=true;
  }finally{setupCheckPending=false;$('setup').disabled=false;$('setup').textContent='Recheck prerequisites';}
}
function detectorItems(){
  const items=catalog.detectors.map(detector=>detectorFits(detector)?detector:{
    ...detector,available:false,block_code:'cryostat_mismatch',reason:'Choose a compatible cryostat for this detector.'
  });
  if(!$('browse-catalog').checked){
    const ready=items.filter(detector=>detector.available===true);
    return ready.length?ready:items.filter(setupRequired);
  }
  return [...items.filter(detector=>detector.available===true),...items.filter(detector=>detector.available!==true)];
}
function sharedModelSelection(){return currentDetector()?.workflow_kind==='local_catalog_workflow_v1';}
function gegiSelection(){return currentDetector()?.workflow_kind==='local_gegi_workflow_v1';}
function selectDetector(preferred=$('detector').value){
  const items=detectorItems();
  options('detector',items,true);
  const choice=items.find(detector=>detector.id===preferred)||items[0];
  $('detector').value=choice?.id||'';
  detectorChanged();
}
function cryostatChanged(){selectDetector();}
function showModelRequirements(d){const list=$('model-parameters');list.replaceChildren();if(!d.parameter_summary?.length&&d.operating_label)list.append(node('li',d.operating_label));for(const p of d.parameter_summary||[]){const row=node('li',p.label+': '+String(p.value)+(p.unit?' '+p.unit:''));list.append(row);}const checks=$('model-checks');checks.replaceChildren();for(const c of d.checks||[]){checks.append(node('li',c.label+' · '+c.status+(c.detail?' · '+c.detail:'')));}$('model-requirements').hidden=!list.children.length&&!checks.children.length;}
function currentDetector(){return catalog?.detectors.find(d=>d.id===$('detector').value);}
function currentSource(){return catalog?.sources.find(s=>s.id===$('source').value);}
function executableSelection(){const d=currentDetector();return d?.available===true&&detectorFits(d)&&currentSource()?.available!==false&&d.sources.includes($('source').value)&&catalog.cryostats.some(c=>c.id===$('cryostat').value&&c.available===true);}
function batchSelection(){return !gegiSelection()&&currentSource()?.id!=='mono_gamma_662_axis_v1';}
function gammaCapability(source=currentSource()){const c=source?.gamma_controls;return source?.id==='mono_gamma_662_axis_v1'&&source.available!==false&&c?.enabled===true&&Number.isFinite(c.energy_keV?.default)&&c.energy_keV.default>0&&c.energy_keV.minimum_exclusive===0&&Array.isArray(c.source_poses)&&c.source_poses.includes(source.pose)&&c.source_poses.every(p=>['nominal','plus5mm'].includes(p))&&Array.isArray(c.direction_global)&&c.direction_global.length===3&&c.direction_global.every(Number.isFinite)&&c.time_ns===0?c:null;}
function gammaEnergy(){const text=$('gamma-energy-keV').value;if(typeof text!=='string'||text.trim()===''||!Number.isFinite(Number(text))||Number(text)<=0)throw Error('Gamma energy must be a finite positive number in keV.');return Number(text);}
function savedGammaEnergy(selection){return selection.gamma_energy_keV??662;}
function gammaFields(){const c=gammaCapability(),gegi=gegiSelection();$('gamma-controls').hidden=!c&&!gegi;$('gegi-source-controls').hidden=!gegi;$('gamma-energy-keV').disabled=!executableSelection()||!c&&!gegi;if(c&&!$('gamma-energy-keV').value)$('gamma-energy-keV').value=String(c.energy_keV.default);$('gamma-limit').textContent=gegi?'Enter gamma energy from 1 to 10000 keV. The GeGI plan records the source position in detector coordinates.':c?'Enter a finite positive energy in keV. Run uses the checked energy and existing source anchor; the global beam direction ['+c.direction_global.join(', ')+'] and creation time '+c.time_ns+' ns stay fixed.':'';}
function angleCapability(source=currentSource()){const c=source?.source_angle;return source?.id!=='mono_gamma_662_axis_v1'&&source?.available!==false&&c?.enabled===true&&Number.isFinite(c.min_deg)&&Number.isFinite(c.max_deg)?c:null;}
function sourceAngle(){if(gegiSelection())return 0;const text=$('angle-deg').value;if(typeof text!=='string'||text.trim()===''||!Number.isFinite(Number(text)))throw Error('Source angle must be a finite number of degrees.');const angle=Number(text),c=angleCapability();if(c?angle<c.min_deg||angle>c.max_deg:angle!==0)throw Error(c?'Source angle must be between '+c.min_deg+' and '+c.max_deg+' degrees.':'This source keeps its fixed position; source angle must be zero.');return angle;}
function angleFields(){
  const c=gegiSelection()?null:angleCapability(),angle=$('angle-deg');
  if(!c||!angle.value)angle.value='0';
  angle.min=c?.min_deg??0;angle.max=c?.max_deg??0;
  $('angle-limit').textContent=c?'Source angle '+c.min_deg+'° to '+c.max_deg+'°. '+c.convention+'.':
    gammaCapability()?'The beam direction is fixed at the selected source anchor.':'This source has a fixed direction.';
}
function poseText(resolved,label){const s=resolved.selection||{};if(s.cryostat==='gegi_cryostat_v1')return label+' · '+(s.source==='gegi_mono_gamma_v1'?s.gamma_energy_keV+' keV':sourceLabel(s.source))+' · source detector xyz ['+(s.source_position_mm||[]).join(', ')+'] mm';const p=resolved.source_pose,g=resolved.gamma_source_configuration,position=g?.position_global_mm||p?.position_global_mm||resolved.source_position_global_mm;if(s.source==='mono_gamma_662_axis_v1')return label+' · '+(g?.energy_keV??savedGammaEnergy(s))+' keV · '+(g?.source_pose??s.pose??'legacy source')+' anchor'+(position?' · global ['+position.join(', ')+'] mm':' · saved position unavailable')+' · beam ['+(g?.direction_global||[0,-1,0]).join(', ')+'] · creation time '+(g?.time_ns??0)+' ns';return label+' · '+(p?'angle '+p.angle_deg+'°':s.angle_deg?'recorded angle '+s.angle_deg+'°; resolved pose unavailable':'legacy fixed pose')+(position?' · global ['+position.join(', ')+'] mm':' · saved position unavailable')+(p?.capsule_axis_global?' · capsule axis ['+p.capsule_axis_global.join(', ')+']':'')+(p?.coordinate_convention?' · '+p.coordinate_convention:'');}
function showPose(resolved=null){$('source-pose-preview').textContent=resolved?poseText(resolved,'Checked effective source pose'):executableSelection()?'Start simulation checks the source energy, angle and position.':'No executable source pose for this catalog model.';$('source-pose-identity').textContent=resolved?JSON.stringify({source_pose:resolved.source_pose||null,source_position_global_mm:resolved.source_position_global_mm,...(resolved.selection?.cryostat==='gegi_cryostat_v1'?{source_position_mm:resolved.selection.source_position_mm,gamma_energy_keV:resolved.selection.gamma_energy_keV}:{}),...(resolved.gamma_source_configuration?{gamma_source_configuration:resolved.gamma_source_configuration}:{})},null,2):'No checked source pose.';}
function exactInteger(text,label,positive=true){if(typeof text!=='string'||! /^[0-9]+$/.test(text))throw Error(label+' must be a decimal integer.');const n=Number(text);if(!Number.isSafeInteger(n)||n<(positive?1:0))throw Error(label+' is outside the exact safe-integer range.');return n;}
function batchRequest(selection){return {kind:'local_scenario_batch_request_v2',schema_version:2,selection};}
function sourcePosition(){return ['x','y','z'].map(axis=>{const text=$('gegi-source-'+axis).value;if(typeof text!=='string'||text.trim()===''||!Number.isFinite(Number(text)))throw Error('GeGI source coordinates must be finite values in mm.');return Number(text);});}
function config(){const electronics={};for(const key of catalog.electronics_keys){const value=$('setting-'+key).value;electronics[key]=key.startsWith('peak_gate_')&&!$('use-peak-gate').checked?null:key==='peak_policy'?value:value===''?null:Number(value);}const selection={name:$('name').value,cryostat:$('cryostat').value,detector:$('detector').value,source:$('source').value,pose:$('pose').value,primary_count:exactInteger($('count').value,'Initial count'),seed:Number($('seed').value),threads:Number($('threads').value),electronics},angle=sourceAngle();if(angle!==0)selection.angle_deg=angle;if(gammaCapability()||gegiSelection())selection.gamma_energy_keV=gammaEnergy();if(gegiSelection())selection.source_position_mm=sourcePosition();return selection;}
function invalidate(){
  selectionVersion++;
  checked=null;
  $('checked-plan').textContent=executableSelection()?'Settings will be checked before the simulation starts.':
    'No run plan for this setup. '+(currentDetector()?.reason||'Read the selected model’s configuration requirements.');
  if(noticeIsCheckedPlan)notice('Settings changed. Start simulation will check the current setup.');
  showSelection();showPose();controls();
}
function controls(){
  const runnable=executableSelection(),blocked=busy||trashBusy||active||!runnable||checked?.execution_enabled===false;
  for(const id of ['check','save'])$(id).disabled=busy||active||!runnable;
  $('load').disabled=busy||active;
  $('start').disabled=blocked;
  let readiness;
  if(busy)readiness='Checking or starting the simulation…';
  else if(active)readiness='Existing work is active or needs inspection. Open My runs for progress and available actions.';
  else if(setupRequired())readiness='Complete setup on this computer before starting a simulation.';
  else if(!runnable)readiness='Simulation unavailable. '+(currentDetector()?.available!==true?
    'View only · '+(currentDetector()?.reason||'No computation connector is available for this model.'):
    'This detector, source or cryostat combination is unavailable.')+' Choose a supported setup.';
  else if(checked?.execution_enabled===false)readiness='Choose a supported source and detector configuration.';
  else readiness='Start simulation checks the environment and settings, then starts this run.';
  if($('run-readiness').textContent!==readiness)$('run-readiness').textContent=readiness;
  for(const id of ['source','pose','count','threads','name','use-peak-gate'])$(id).disabled=!runnable;
  $('cryostat').disabled=busy||active;
  $('angle-deg').disabled=!runnable||!angleCapability()||gegiSelection();
  $('gamma-energy-keV').disabled=!runnable||!gammaCapability()&&!gegiSelection();
  for(const axis of ['x','y','z'])$('gegi-source-'+axis).disabled=!runnable||!gegiSelection();
  $('seed').disabled=!runnable||!batchSelection()&&currentSource()?.fixed_seed!=null;
  for(const key of catalog?.electronics_keys||[])$('setting-'+key).disabled=!runnable||key.startsWith('peak_gate_')&&!$('use-peak-gate').checked;
  savedGeGIControls();dualControls();candidateControls();sourceStudyControls();
}
function sourceLabel(id){return id==='mono_gamma_662_axis_v1'?'Monoenergetic gamma beam':catalog?.sources.find(s=>s.id===id)?.label||id;}
function savedSourceLabel(selection){return sourceLabel(selection.source)+(['mono_gamma_662_axis_v1','gegi_mono_gamma_v1'].includes(selection.source)?' · '+savedGammaEnergy(selection)+' keV':'');}
function detectorChanged(){
  const previous=$('source').value,original=currentDetector();
  $('model-panel').hidden=!original;
  showSetupGuidance(original);
  if(!original){
    options('source',[]);options('pose',[]);
    $('model-capability').textContent='No compatible detector is available in this cryostat. Choose another cryostat or browse the full catalog.';
    invalidate();return;
  }
  const d=detectorFits(original)?original:{...original,available:false,sources:[],reason:'This detector requires a different cryostat. Select a compatible cryostat.'};
  const sources=catalog.sources.filter(source=>d.sources.includes(source.id)).map(source=>({...source,label:sourceLabel(source.id)}));
  options('source',sources.length?sources:setupRequired(d)?[{id:'',label:'Available after setup'}]:[]);
  $('source').value=sources.some(source=>source.id===previous)?previous:sources[0]?.id||'';
  if(gegiSelection()&&previous!=='gegi_mono_gamma_v1'){$('count').value='100';$('seed').value='26101701';}
  $('operating-details').textContent=d.operating_label||'';
  $('numerics').textContent=gegiSelection()?'GeGI numerical, seed and field-cache settings are recorded in the checked plan. Each native drift realization supplies all 34 contact signals.':catalog.numerics||'';
  showModel(d);sourceChanged();
}
function showModel(d){const m=d.model||{},count=catalog.detectors.filter(x=>x.available===true).length;
$('catalog-counts').textContent=catalog.detectors.length+' catalog models can be inspected; '+count+' have supported local computation connectors. The public website shows saved results.';
$('model-capability').textContent=d.available?'Ready for simulation in this cryostat.':setupRequired(d)?'Setup required on this computer.':'View only · '+(d.reason||'No executable configuration is available for this setup.');$('model-capability-details').textContent=d.reason||d.operating_label||'';
$('model-title').textContent=d.id;$('model-summary').textContent=[d.type_label,m.group,m.status,m.coordinate_system?m.coordinate_system+' coordinates':''].filter(Boolean).join(' · ');
$('model-contact-summary').textContent=(m.contacts||[]).length+' contacts · catalog readout contact '+(m.readout_contact_id??'unavailable');if($('model-contact-list').dataset.model!==d.id){$('model-contact-list').open=false;$('model-contact-list').dataset.model=d.id;}$('model-contacts').replaceChildren();$('model-contacts').tabIndex=(m.contacts||[]).length>8?0:-1;for(const c of m.contacts||[])$('model-contacts').append(node('li','Contact '+c.id+' · '+c.name+' · '+(c.potential_V>0?'+':'')+c.potential_V+' V'+(c.id===m.readout_contact_id?' · catalog readout':'')));
$('model-assumptions').textContent=(m.assumptions||[]).join(' ');$('model-variant').textContent=d.id==='GeRC02'?'Preview: frozen catalog Ge30min base. Computation: separate Li50min variant at 553.15 K; stored 78 K, runtime 77 K; fresh fields.':'';
showModelRequirements(d);$('model-identity').textContent=JSON.stringify(m,null,2);$('model-view').href=d.geometry_url||'';$('model-view').hidden=!d.geometry_url;loadModelPreview(d);}
async function loadModelPreview(detector){
  const generation=++modelPreviewGeneration;
  $('model-preview-fallback').hidden=true;
  $('model-preview-facts').replaceChildren();
  for(const item of (detector.parameter_summary||[]).slice(0,4)){
    $('model-preview-facts').append(node('p',item.label+': '+item.value+(item.unit?' '+item.unit:'')));
  }
  $('model-preview-facts').append(node('p',(detector.model?.contacts||[]).length+' electrical contacts'));
  if(modelPreviewUrl){URL.revokeObjectURL(modelPreviewUrl);modelPreviewUrl=null;}
  $('model-preview-box').hidden=true;
  $('model-preview').removeAttribute('src');
  $('model-preview-status').textContent='Loading saved catalog geometry…';
  try{
    const response=await fetch('/api/model-preview?'+new URLSearchParams({model:detector.id}),{headers:{'X-Control-Token':token},cache:'no-store'});
    if(!response.ok)throw Error('Saved preview unavailable.');
    const blob=await response.blob();
    if(generation!==modelPreviewGeneration||currentDetector()?.id!==detector.id)return;
    modelPreviewUrl=URL.createObjectURL(blob);
    $('model-preview').src=modelPreviewUrl;
    $('model-preview').alt=detector.id+' saved catalog geometry';
    $('model-preview-box').hidden=false;
    $('model-preview-status').textContent='';
  }catch(e){
    if(generation===modelPreviewGeneration){
      $('model-preview-fallback').hidden=false;
      $('model-preview-status').textContent='Saved geometry preview is unavailable in this package. The model parameters remain available.';
    }
  }
}
function showSelection(){if(!catalog)return;$('count-label').textContent=initialCountLabel({source:$('source').value});$('setup-preview').textContent=executableSelection()?'Current setup · '+$('detector').value+' · '+sourceLabel($('source').value)+(currentSource()?.id==='mono_gamma_662_axis_v1'?' · '+(gammaCapability()?$('gamma-energy-keV').value:662)+' keV · '+$('pose').value+' anchor':'')+' · '+$('count').value+' '+initialCountLabel({source:$('source').value}).toLowerCase()+' · '+$('threads').value+' Julia threads'+(angleCapability()?' · '+$('angle-deg').value+'° source angle':''):'Inspecting catalog model · '+$('detector').value+' · view only; no source or computation selected';}
function showRun(job){const changed=selectedJob!==job.name||selectedRun?.configuration_sha256!==job.configuration_sha256;if(changed){$('run-stage-details').open=['running','stop_requested'].includes(job.status);eventFindGeneration++;$('event-find-button').disabled=false;resultGeneration++;plotGeneration++;result=null;resetResultOptions();resetGeGIResult();$('result').hidden=true;$('plots').replaceChildren();clearSavedSelection();$('saved-artifacts').replaceChildren();}selectedJob=job.name;selectedRun=job;$('selected').textContent='Selected run · '+job.name+' · '+job.selection.detector+' · '+savedSourceLabel(job.selection)+' · '+job.selection.primary_count+' initial primaries';$('saved-source-pose').textContent=poseText(job,'Selected run source pose');$('run-plan').textContent=JSON.stringify({configuration_sha256:job.configuration_sha256,selection:job.selection,source_pose:job.source_pose||null,source_position_global_mm:job.source_position_global_mm,...(job.gamma_source_configuration?{gamma_source_configuration:job.gamma_source_configuration}:{})},null,2);stageList(job.stages,job.execution_contract==='serial_batches_v3');responseProgress(job);batchProgress(job);}
function sourceChanged(){const s=currentSource();gammaFields();angleFields();if(!s){options('pose',setupRequired()?[{id:'',label:'Available after setup'}]:[]);if(!$('count').value)$('count').value='500';$('source-details').textContent=setupRequired()?'Complete the setup guide to enable sources for this detector.':'Select a detector with a compatible source.';$('source-identity').textContent='';invalidate();return;}if(gegiSelection()){options('pose',[{id:'custom',label:'Custom detector-coordinate position'}]);$('pose').value='custom';$('count').readOnly=false;$('count-limit').textContent='GeGI accepts 1–10000 initial gamma primaries per run. Start with 100; runtime and storage depend on the selected settings.';$('seed').disabled=false;$('angle-limit').textContent='GeGI uses the three recorded source coordinates. Capsule rotation does not apply.';$('source-details').textContent='Isotropic monoenergetic gamma point source. The count includes every emitted gamma, including misses. Use the two-source acquisition panel for fresh Cs-137 and Co-60 decays on one continuous readout clock.';$('source-identity').textContent=JSON.stringify({source_id:s.id,count_unit:'emitted gamma primaries',coordinate_system:'detector_xyz',position_unit:'mm',energy_unit:'keV',source_contract:s.source_contract},null,2);invalidate();return;}const gamma=gammaCapability(s);options('pose',gamma?gamma.source_poses.map(id=>({id,label:id==='nominal'?'Nominal source anchor':'+5 mm along global y'})):[{id:s.pose,label:s.pose_label||s.pose}]);$('pose').value=s.pose;const batching=batchSelection();$('count').readOnly=!batching;if(!batching)$('count').value=String(s.counts[0]);else if(!$('count').value)$('count').value='500';$('count-limit').textContent=batching?'Enter a positive integer.':'This gamma connector uses 20 photons and a fixed radiation seed.';$('seed').disabled=!batching&&s.fixed_seed!=null;if($('seed').disabled)$('seed').value=String(s.fixed_seed);$('source-details').textContent=[s.details||s.reason,s.count_unit?'Count unit: '+s.count_unit+'.':null,s.position_global_mm?(gamma?'Catalog default anchor':'Catalog fixed or zero-angle position')+' ['+s.position_global_mm.join(', ')+'] mm in the global frame.':null].filter(Boolean).join(' ');$('source-identity').textContent=JSON.stringify({source_id:s.id,count_unit:s.count_unit,position_global_mm:s.position_global_mm,source_angle:s.source_angle,gamma_controls:s.gamma_controls,source_contract:s.source_contract,acceptance:s.acceptance},null,2);invalidate();}

function electronics(){for(const key of catalog.electronics_keys){const [name,unit]=labels[key],label=node('label',name+(unit?' · '+unit:''));let input;if(key==='peak_policy'){input=node('select');for(const [value,text] of [['signed_input_positive_peak','Signed input, positive peak'],['legacy_reject_negative_input','Reject negative input']]){const o=node('option',text);o.value=value;input.append(o);}}else{input=node('input');input.type='number';input.step=key==='adc_bits'?'1':'any';}input.id='setting-'+key;label.htmlFor=input.id;input.value=catalog.electronics_defaults[key]??'';input.addEventListener('input',invalidate);label.append(input);$('electronics').append(label);}gateFields();}
function gateFields(){for(const key of ['peak_gate_start_ns','peak_gate_end_ns'])$('setting-'+key).disabled=!$('use-peak-gate').checked;}
$('use-peak-gate').onchange=()=>{gateFields();invalidate();};
function stageList(stages={},batched=false){$('pipeline').replaceChildren();const entries=batched?Object.keys(stages).map(key=>[key,stageNames[key]||key.replaceAll('_',' ')]):Object.entries(stageNames).filter(([key])=>key!=='native_preparation');for(const [key,title] of entries){const r=stages[key],row=node('div',undefined,'stage '+(r?.status||''));row.append(node('span',undefined,'dot'));const titleBox=node('div',title,'stage-title');titleBox.append(node('small',r?.reuse?(typeof r.original_elapsed_seconds==='number'?'Reused · originally '+r.original_elapsed_seconds.toFixed(2)+' s':'Reused · saved artifacts verified; original execution time unavailable'):typeof r?.elapsed_seconds==='number'?r.elapsed_seconds.toFixed(2)+' s observed':r?.status==='completed'?'Completed · saved receipt':'Waiting for execution'));row.append(titleBox,node('span',r?.reuse?'Reused':r?.status==='completed'?'Completed':r?.status?.replaceAll('_',' ')||'Pending','pill'));$('pipeline').append(row);}}
function batchProgress(job){const p=job.batch_progress;$('batch-progress').textContent=job.execution_contract==='serial_batches_v3'?(p?'Completed '+(p.completed_batch_count??0)+'/'+(p.batch_count??job.batching?.batch_count)+' batches · '+(p.completed_primary_count??0)+'/'+job.selection.primary_count+' initial primaries'+(Number.isInteger(p.active_batch_index)?' · active batch '+p.active_batch_index:'')+(p.active_stage?' · '+p.active_stage.replaceAll('_',' '):''):'Checked serial plan · '+job.batching?.batch_count+' batches · '+job.selection.primary_count+' initial primaries · awaiting the first receipt'):'';}
function responseProgress(job){const p=job.response_progress;$('response-progress').textContent=p?'Native stage: '+p.stage.replaceAll('_',' ')+' · '+p.status+(p.expected_primary_count!==null?' · '+p.completed_primary_count+'/'+p.expected_primary_count+' original primaries':'')+' · '+p.elapsed_seconds.toFixed(2)+' s observed':'';}
function action(label,fn,key=label,refresh=true){const b=node('button',label);b.dataset.renderKey='action:'+key;b.runAction=fn;b.onclick=async()=>{const actionKey=b.runActionKey||b;if(b.disabled||pendingActions.has(actionKey))return;const focused=document.activeElement===b;pendingActions.set(actionKey,b);b.disabled=true;try{await b.runAction();if(refresh)await poll();}catch(e){notice(e.message,true);}finally{const current=pendingActions.get(actionKey);pendingActions.delete(actionKey);if(current?.isConnected){current.disabled=!!current.runActionBlocked;if(current===b&&focused&&document.activeElement===document.body)current.focus({preventScroll:true});}}};return b;}
// Reconcile only these polled lists. Keep surviving controls in place; merely
// appending an existing focused node again would also lose browser focus.
function runKey(n,key){n.dataset.renderKey=key;return n;}
function visitRunNodes(n,fn){fn(n);for(const child of n.children)visitRunNodes(child,fn);}
function bindRunActions(card){visitRunNodes(card,n=>{if(n.runAction){n.runActionKey=card.dataset.renderKey+'/'+n.dataset.renderKey;n.disabled=!!n.runActionBlocked||pendingActions.has(n.runActionKey);}});}
function syncRunNode(current,next){
  if(current.className!==next.className)current.className=next.className;
  if(next.runAction){current.runAction=next.runAction;current.runActionKey=next.runActionKey;current.runActionBlocked=next.runActionBlocked;current.title=next.title;current.disabled=!!current.runActionBlocked||pendingActions.has(current.runActionKey);if(pendingActions.has(current.runActionKey))pendingActions.set(current.runActionKey,current);}
  if(next.tagName.toLowerCase()==='input'){current.id=next.id;current.maxLength=next.maxLength;current.oninput=next.oninput;return;}
  if(next.tagName.toLowerCase()==='label')current.htmlFor=next.htmlFor;
  if(!next.children.length){if(current.textContent!==next.textContent)current.textContent=next.textContent;return;}
  syncRunChildren(current,next);
}
function syncRunChildren(current,next){
  const old=[...current.children],keyed=new Map(old.filter(n=>n.dataset.renderKey).map(n=>[n.dataset.renderKey,n]));
  if(!old.length)current.textContent='';
  const desired=[...next.children].map((n,index)=>{const previous=n.dataset.renderKey?keyed.get(n.dataset.renderKey):old[index]?.dataset.renderKey?null:old[index];if(previous&&previous.tagName===n.tagName){syncRunNode(previous,n);return previous;}if(n.runAction&&pendingActions.has(n.runActionKey))pendingActions.set(n.runActionKey,n);return n;});
  for(const [index,n]of desired.entries())if(current.children[index]!==n)current.insertBefore(n,current.children[index]||null);
  for(const n of [...current.children])if(!desired.includes(n))current.removeChild(n);
}
function syncRunList(container,cards,emptyText=''){
  const focused=document.activeElement,inside=focused&&container.contains(focused),caret=inside&&Number.isInteger(focused.selectionStart)?[focused.selectionStart,focused.selectionEnd,focused.selectionDirection]:null;
  const next=node('div');next.append(...cards);syncRunChildren(container,next);if(!cards.length&&container.textContent!==emptyText)container.textContent=emptyText;
  visitRunNodes(container,n=>{if(n.runAction&&pendingActions.has(n.runActionKey))pendingActions.set(n.runActionKey,n);});
  // Reordering may require a DOM move. Restore only the same surviving control,
  // never an unavailable action or another run's similarly labelled button.
  if(inside&&focused.isConnected&&!focused.disabled&&document.activeElement!==focused){focused.focus({preventScroll:true});if(caret)focused.setSelectionRange(...caret);}
}
async function artifact(name,file,rawDownload=false){const r=await fetch('/api/workflow-file?'+new URLSearchParams({name,file,...(rawDownload?{download:'1'}:{})}),{headers:{'X-Control-Token':token},cache:'no-store'});if(!r.ok){const e=await r.json();throw Error(e.error||'Artifact unavailable.');}return r;}
async function download(name,file){const r=await artifact(name,file,true),blob=await r.blob(),url=URL.createObjectURL(blob),a=node('a');a.href=url;a.download=name+'-'+file.replaceAll('/','-');a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
async function openLogFile(name,file,label){const response=await artifact(name,file),bytes=new Uint8Array(await response.arrayBuffer());const text=new TextDecoder(bytes[1]===0||bytes[0]===255&&bytes[1]===254?'utf-16le':'utf-8').decode(bytes);$('log-title').textContent=name+' · '+label;$('log-text').textContent=text;$('log-view').hidden=false;$('log-view').scrollIntoView({behavior:'smooth'});}
async function openLog(name,stage){return openLogFile(name,stage+'.log',stageNames[stage]||stage);}
function renderLegacy(state){const cards=[],held=(state.gamma?.jobs||[]).filter(j=>j.blocks_new_work===true);$('legacy-notice').hidden=!held.length;if(held.length){$('legacy-notice').textContent=held.some(j=>j.can_verify)?'Before starting another calculation, choose Verify saved completion in Previous saved jobs and recovery. This reads existing results only.':'Saved Gamma work needs verification or inspection before a new calculation. Verify saved completion is currently unavailable because its activity or uncertainty is unresolved, or its terminal files are incomplete. Open Help → Research tools for the saved job and recorded error.';}for(const job of state.gamma?.jobs||[]){const row=runKey(node('div',undefined,'run'),'gamma:'+JSON.stringify(job.id??job.label));row.append(node('strong','Saved gamma · '+job.label),node('p',job.status));if(job.error)row.append(node('p',job.error.message,'muted'));if(job.can_verify)row.append(action('Verify saved completion',()=>api('/api/gamma-verify',{job_id:job.id})));else if(job.blocks_new_work===true)row.append(node('p','Verify saved completion reads terminal results only. It stays unavailable while this saved job’s activity, uncertainty or incomplete output is unresolved.','muted'));bindRunActions(row);cards.push(row);}for(const job of state.jobs||[]){const row=runKey(node('div',undefined,'run'),'native:'+job.name);row.append(node('strong','Saved native example · '+job.name),node('p',job.status+' · retained history'));cards.push(row);}syncRunList($('legacy-runs'),cards);$('legacy-recovery').hidden=!cards.length;if(!cards.length)$('legacy-recovery').open=false;}
function renderJobs(state){
  active=state.busy;
  if(runStatusNotice){
    const job=state.jobs.find(job=>job.name===runStatusNotice.name&&job.configuration_sha256===runStatusNotice.configuration_sha256);
    if(job&&job.status!==runStatusNotice.status)showRunStatusNotice(job);
  }
  knownRuns=state.jobs;if(!knownRuns.some(job=>job.name===selectedJob))selectedJob=knownRuns.at(-1)?.name??null;
  const cards=[],detailCards=[];
  for(const job of [...state.jobs].reverse()){
    const card=runKey(node('div',undefined,'run'),'workflow:'+JSON.stringify([job.name,job.configuration_sha256]));
    card.append(node('strong',job.name+' · '+job.selection.detector),node('p',savedSourceLabel(job.selection)+' · '+job.selection.primary_count+' primaries · '+(stateNames[job.status]||job.status)));
    if(job.error)card.append(node('p',job.error,'error'));
    card.append(action('View stages',()=>{$('run-stage-details').open=true;showRun(job);}),action('Copy as new run',()=>copyAsNewRun(job)),deleteRunButton(job));
    if(['running','stop_requested'].includes(job.status))card.append(action(job.execution_contract==='serial_batches_v3'?'Stop at next boundary':'Stop after current stage',()=>api('/api/workflow/stop',{name:job.name})));
    if(job.status==='stopped')card.append(action('Resume saved settings',()=>api('/api/workflow/resume',{name:job.name})));
    if(job.can_verify_saved_execution)card.append(node('p','After a CLI Resume finishes or stops at a new sealed boundary, verify its saved execution here. This checks existing results and preserves the original failed launch evidence.','muted'),action('Verify saved execution',async()=>{const next=await api('/api/workflow/verify',{name:job.name});showRun(next);notice('Saved execution verified. The original failed launch evidence is preserved.');},'workflow-verify'));
    if(['completed','completed_with_native_failures'].includes(job.status)||job.execution_contract==='serial_batches_v3'&&job.status==='stopped'&&job.batch_progress?.completed_batch_count>0){const open=action('Open results',()=>openResult(job));open.className='primary';card.append(open,action('Download settings',()=>download(job.name,'resolved-config.json')),action('Download run receipt',()=>download(job.name,'run.json')));}
    if(job.status==='dispatch_uncertain'){
      if(job.can_recover_launch)card.append(node('p','The saved launch record proves process creation was never invoked. Recovery checks the evidence and preserves its plan, error and logs. A failed new run needs a new name; a failed Resume returns to its unchanged sealed boundary.','muted'),action('Recover not-launched failure',async()=>{const next=await api('/api/workflow/recover-launch',{name:job.name});showRun(next);notice(next.status==='stopped'?'The unchanged sealed boundary is available for Resume. The failed launch evidence stays saved.':'Failed launch evidence preserved. Check a new run name to continue.');}));
      else{if(!job.can_verify_saved_execution)card.append(action('Verify existing completion',()=>api('/api/workflow/verify',{name:job.name}),'workflow-verify'));if(job.can_inspect_failure!==false)card.append(action('Inspect denied launch',()=>api('/api/workflow/inspect-failure',{name:job.name})));}
    }
    if(job.status==='launch_failed')card.append(node('p','No calculation started. Original launch evidence is preserved; Check a new run name to continue.','muted'));
    if(job.can_finalize_results)card.append(node('p','The response worker finished. Finalize saved results verifies existing science, preserves the original failed receipt and creates the results page. No simulation is repeated.','muted'),action('Finalize saved results',async()=>{const next=await api('/api/workflow/finalize-results',{name:job.name});showRun(next);notice('Saved results verified and finalized. Original science and compute timings were preserved.');}));
    if(job.can_continue_prefix){
      const label=runKey(node('label','New run name for '+job.name),'continuation-name'),input=runKey(node('input'),'continuation-input');
      input.id='continue-name-'+job.id;label.htmlFor=input.id;input.maxLength=48;
      input.value=continuationNames.get(job.name)??job.name+'-continued';
      input.oninput=function(){continuationNames.set(job.name,this.value);};label.append(input);
      card.append(node('p','Keep this run’s detector, source and electronics settings. Reuse verified transport; calculate charge and readout in a new run.','muted'),label,
        action('Continue from verified transport',async()=>{const next=await api('/api/workflow/continue-prefix',{name:job.name,new_name:$(input.id).value});showRun(next);notice('Reserved '+next.name+'. Verified transport is reused; response and results will run.');}));
    }
    const details=runKey(node('details'),'stage-details'),summary=runKey(node('summary','Stage receipts and logs'),'stage-summary');details.dataset.run=job.name;details.append(summary);
    for(const [stage,r]of Object.entries(job.stages)){details.append(node('p',(stageNames[stage]||stage.replaceAll('_',' '))+' · '+r.status));if(stage!=='results'&&job.execution_contract!=='serial_batches_v3')details.append(action('Open '+stage+' log',()=>openLog(job.name,stage),'stage-log:'+stage));}for(const log of job.logs||[])details.append(action('Open '+log.label+' log',()=>openLogFile(job.name,log.file,log.label),'saved-log:'+log.file));if(job.batch_progress)details.append(node('pre',JSON.stringify(job.batch_progress,null,2)));
    details.append(node('pre',JSON.stringify(job.stages,null,2)));card.append(details);bindRunActions(card);
    const row=runKey(node('div',undefined,'run run-row'),'workflow:'+JSON.stringify([job.name,job.configuration_sha256]));
    row.append(
      node('strong',job.name),
      node('p',job.selection.detector+' · '+savedSourceLabel(job.selection)+' · '+job.selection.primary_count+' '+initialCountLabel(job.selection).toLowerCase()),
      node('small',job.created_utc||'Saved creation time unavailable'),
      node('span',stateNames[job.status]||job.status,'pill'),
      action('Open run',()=>selectRun(job)),deleteRunButton(job)
    );
    bindRunActions(row);cards.push(row);
    if(selectedJob===job.name)detailCards.push(card);
    if(selectedJob===job.name)showRun(job);
  }
  syncRunList($('runs'),cards,'No runs created in this application.');syncRunList($('run-detail-content'),detailCards);controls();renderTrash();
}
async function poll(){const generation=++pollGeneration;try{const [state,legacy]=await Promise.all([api('/api/workflow/state'),api('/api/state')]);if(generation!==pollGeneration)return;renderJobs(state);renderLegacy(legacy);if(savedGeGIJob)void pollSavedGeGI();if(dualJob?.status==='running')void inspectDualJob(dualJob.name);if(['running','stop_requested'].includes(candidateJob?.status)||candidateJob?.analysis?.status==='running'||candidateJob?.range_analysis?.status==='running'||['running','stop_requested'].includes(candidateJob?.reconstruction?.status))void inspectCandidateJob(candidateJob.name);if(['running','stop_requested'].includes(candidateReconstruction?.status))void loadCandidateReconstruction(true);if(['running','stop_requested'].includes(sourceStudy?.status)&&!sourceStudyBusy)void inspectSourceStudy(sourceStudy.name);}catch(e){if(generation===pollGeneration)notice(e.message,true);}}

function savedGeGIControls(){
  const hasInput=!!savedGeGIOptions?.campaigns?.some(c=>c.id===$('gegi-saved-campaign').value),status=savedGeGIJob?.status;
  $('gegi-saved-start').disabled=savedGeGIBusy||busy||active||!hasInput;
  $('gegi-saved-resume').disabled=savedGeGIBusy||busy||active||savedGeGIJob?.input_kind==='standalone'||savedGeGIJob?.resume_supported===false||!['interrupted','failed','stopped_saved_reconstruction'].includes(status);
  $('gegi-saved-stop').disabled=savedGeGIBusy||savedGeGIJob?.input_kind==='standalone'||savedGeGIJob?.stop_supported===false||status!=='running';
  $('gegi-saved-refresh').disabled=savedGeGIBusy;
}
function showSavedGeGI(job){
  savedGeGIJob=job;const progress=job.progress||{},counts=job.summary?.counts||progress.counts||{};
  $('gegi-saved-status').className='notice '+(job.status==='failed'?'error':'');
  $('gegi-saved-status').textContent=job.name+' · '+job.status.replaceAll('_',' ')+(progress.chunks!==undefined?' · '+progress.chunks+' completed chunks':'')+(counts.initial_primaries!==undefined?' · '+counts.initial_primaries+' initial primaries':'')+(counts.zero_deposit_primaries!==undefined?' · '+counts.zero_deposit_primaries+' zero-deposit':'')+(counts.nonzero_primaries!==undefined?' · '+counts.nonzero_primaries+' original nonzero primaries':'')+(counts.pulse_groups!==undefined?' · '+counts.pulse_groups+' original pulse groups':'')+(counts.conditional_candidate_groups!==undefined?' · '+counts.conditional_candidate_groups+' conditional candidate groups':'')+(counts.validated_recovered_groups!==undefined?' · '+counts.validated_recovered_groups+' validated recovered groups':'')+(job.capability_note?' · '+job.capability_note:'')+(job.error?' · '+job.error:'');
  $('gegi-saved-path').textContent='Saved derivative folder: '+job.output_path+'. '+(job.input_kind==='standalone'?'Original signals and stage files remain in .local/runs/'+job.source_run_name+'/. Original nonzero IDs, counts and failure records are retained.':'Chunk files retain original nonzero IDs; original campaign counts and failures remain in the summary.');
  $('gegi-saved-record').textContent=JSON.stringify(job,null,2);$('gegi-saved-files').replaceChildren();
  for(const file of (job.files||['identity.json','progress.json',...(job.summary?['summary.json','COMPLETE.json']:[])]).filter(file=>file!=='results.json')){
    const b=node('button','Open '+file);b.onclick=async()=>{try{const value=await api('/api/workflow/gegi-saved/file?'+new URLSearchParams({name:job.name,file}));if(savedGeGIJob?.name===job.name)$('gegi-saved-record').textContent=JSON.stringify(value,null,2);}catch(e){$('gegi-saved-status').textContent=e.message;}};$('gegi-saved-files').append(b);
  }
  if(job.input_kind==='standalone'&&job.status==='completed_conditional_reconstruction'){
    const b=node('button','Open reconstructed results');b.onclick=()=>openSavedGeGIResult(job);$('gegi-saved-files').append(b);
  }
  savedGeGIControls();
}
async function openSavedGeGIResult(job){
  resetGeGIResult();let generation=gegiGeneration;
  try{
    const [state,data]=await Promise.all([api('/api/workflow/state'),api('/api/workflow/gegi-summary?'+new URLSearchParams({name:job.source_run_name,derivative:job.name}))]);
    if(generation!==gegiGeneration||savedGeGIJob?.name!==job.name)return;
    const source=state.jobs.find(j=>j.name===job.source_run_name&&j.workflow_kind==='local_gegi_workflow_v1');
    if(!source)throw Error('The original owned GeGI run is unavailable. Refresh saved inputs.');
    if(data.saved_derivative_name!==job.name)throw Error('Saved GeGI reconstruction and selected derivative identities differ.');
    knownRuns=state.jobs;selectRun(source);const opening=openGeGIResult(source,data,job.name);generation=gegiGeneration;await opening;
  }catch(e){if(generation===gegiGeneration&&savedGeGIJob?.name===job.name)$('gegi-saved-status').textContent=e.message;}
}
async function pollSavedGeGI(){
  if(!savedGeGIJob)return;const name=savedGeGIJob.name,generation=++savedGeGIGeneration;
  try{const job=await api('/api/workflow/gegi-saved/state?'+new URLSearchParams({name}));if(generation===savedGeGIGeneration&&savedGeGIJob?.name===name)showSavedGeGI(job);}
  catch(e){if(generation===savedGeGIGeneration)$('gegi-saved-status').textContent=e.message;}
}
async function refreshSavedGeGI(){
  savedGeGIBusy=true;savedGeGIControls();
  try{
    const value=await api('/api/workflow/gegi-saved/options');if(value.kind!=='gegi_saved_options_v1'||!Array.isArray(value.campaigns)||!Array.isArray(value.calibrations)||!Array.isArray(value.jobs))throw Error('Unsupported saved GeGI inventory.');
    savedGeGIOptions=value;const selectedCampaign=$('gegi-saved-campaign').value,selectedCalibration=$('gegi-saved-calibration').value,selectedJob=savedGeGIJob?.name;
    options('gegi-saved-campaign',value.campaigns);options('gegi-saved-calibration',[{id:'',label:'None · unsupported depth remains unknown'},...value.calibrations]);
    if(value.campaigns.some(c=>c.id===selectedCampaign))$('gegi-saved-campaign').value=selectedCampaign;
    if(value.calibrations.some(c=>c.id===selectedCalibration))$('gegi-saved-calibration').value=selectedCalibration;
    options('gegi-saved-job',[{id:'',label:'Choose a saved derivative'},...value.jobs.map(j=>({id:j.name,label:j.name+' · '+j.status.replaceAll('_',' ')}))]);
    if(selectedJob&&value.jobs.some(j=>j.name===selectedJob))$('gegi-saved-job').value=selectedJob;
    if(!savedGeGIJob)$('gegi-saved-status').textContent=value.campaigns.filter(c=>c.input_kind==='standalone').length+' completed standalone runs, '+value.campaigns.filter(c=>c.input_kind!=='standalone').length+' completed sealed campaigns and '+value.calibrations.length+' saved template folders available. '+(value.campaigns.length?'Choose inputs and a new derivative name.':'Complete a GeGI run in Control or import saved campaign stores; no example data are bundled.');
  }catch(e){$('gegi-saved-status').textContent=e.message;}
  finally{savedGeGIBusy=false;savedGeGIControls();}
}
async function reprocessSavedGeGI(resume=false){
  if(resume&&(savedGeGIJob?.input_kind==='standalone'||savedGeGIJob?.resume_supported===false)){$('gegi-saved-status').textContent=savedGeGIJob.capability_note||'This saved reconstruction has no resume boundary.';return;}
  savedGeGIBusy=true;savedGeGIControls();
  try{
    const request=resume?{campaign_id:savedGeGIJob.campaign_id,calibration_id:savedGeGIJob.calibration_id,name:savedGeGIJob.name,resume:true}:{campaign_id:$('gegi-saved-campaign').value,calibration_id:$('gegi-saved-calibration').value,name:$('gegi-saved-name').value,resume:false};
    const job=await api('/api/workflow/gegi-saved/reprocess',request);showSavedGeGI(job);await poll();await refreshSavedGeGI();
  }catch(e){$('gegi-saved-status').textContent=e.message;}
  finally{savedGeGIBusy=false;savedGeGIControls();}
}
$('gegi-saved-refresh').onclick=refreshSavedGeGI;
$('gegi-saved-campaign').onchange=$('gegi-saved-calibration').onchange=savedGeGIControls;
$('gegi-saved-start').onclick=()=>reprocessSavedGeGI(false);$('gegi-saved-resume').onclick=()=>reprocessSavedGeGI(true);
$('gegi-saved-stop').onclick=async()=>{if(savedGeGIJob?.input_kind==='standalone'||savedGeGIJob?.stop_supported===false){$('gegi-saved-status').textContent=savedGeGIJob.capability_note||'This saved reconstruction has no stop boundary.';return;}savedGeGIBusy=true;savedGeGIControls();try{showSavedGeGI(await api('/api/workflow/gegi-saved/stop',{name:savedGeGIJob.name}));}catch(e){$('gegi-saved-status').textContent=e.message;}finally{savedGeGIBusy=false;savedGeGIControls();}};
$('gegi-saved-job').onchange=()=>{const job=savedGeGIOptions?.jobs.find(j=>j.name===$('gegi-saved-job').value);++savedGeGIGeneration;if(job){showSavedGeGI(job);void pollSavedGeGI();}else{savedGeGIJob=null;$('gegi-saved-record').textContent='No derivative selected.';$('gegi-saved-files').replaceChildren();$('gegi-saved-path').textContent='';savedGeGIControls();}};

function dualSourceIds(){return ['a','b'].map(side=>$('gegi-dual-source-'+side).value);}
function dualControls(){
  $('gegi-dual-start').disabled=dualBusy||busy||active||dualJob?.status==='running'||
    !dualSourceIds().every(id=>dualLibraries.some(library=>library.id===id));
  $('gegi-dual-refresh').disabled=dualBusy;
  $('gegi-dual-job').disabled=dualBusy;
}
function dualStatus(text,error=false){const target=$('gegi-dual-status');target.textContent=text;target.className='notice '+(error?'error':'okay');}
function setDualOptions(value,name){
  dualLibraries=value.libraries;
  const libraries=dualLibraries.map(item=>({id:item.id,label:item.isotope+' · ['+item.source_position_mm.join(', ')+'] mm · '+item.label}));
  for(const suffix of ['a','b']){
    const id='gegi-dual-source-'+suffix,prior=$(id).value;
    options(id,[{id:'',label:'Choose a library'},...libraries]);
    if(libraries.some(item=>item.id===prior))$(id).value=prior;
  }
  options('gegi-dual-job',[{id:'',label:'Choose an acquisition'},...value.jobs.map(job=>({id:job.name,label:job.name+' · '+job.status}))]);
  if(value.jobs.some(job=>job.name===name))$('gegi-dual-job').value=name;
}
async function refreshDualSources(){
  dualBusy=true;dualControls();
  try{
    const value=await api('/api/workflow/gegi-dual/options');setDualOptions(value,dualJob?.name);
    const rejected=value.rejected.map(item=>item.label+' — '+item.error).join(' ');
    const libraryCount=dualLibraries.length,jobCount=value.jobs.length;
    let message=libraryCount+' saved source '+(libraryCount===1?'library':'libraries')+' · '+jobCount+' saved acquisition'+(jobCount===1?'':'s')+'.';
    if(dualLibraries.length)message+=' Library coordinates are recorded global x, y, z in millimetres.';
    else if(!value.jobs.length)message+=' Copy a sealed source chunk into the import folder above.';
    dualStatus(message+(rejected?' '+rejected:''),!!rejected);
  }catch(e){dualStatus(e.message,true);}finally{dualBusy=false;dualControls();}
}
function dualSpectrum(histogram,denominator,{title='Combined slow-energy spectrum',stage='gegi_dual_event_energy',
    denominatorUnit='qualified triggers',color='#007d8a'}={}){
  const edges=histogram.bin_edges_keV,counts=histogram.counts,width=edges[1]-edges[0];
  const inside=counts.reduce((a,b)=>a+b,0),total=inside+histogram.underflow+histogram.overflow;
  return histogramFigure({title,stage,color,domain:[edges[0],edges.at(-1),width],denominator,denominatorUnit,inside,
    underflow:histogram.underflow, overflow:histogram.overflow, notSelected:denominator-total,
    bins:new Map(counts.map((count,index)=>[index,count]))});
}
function dualStripLabel(face,id){return face+String(face==='X'?id:id-17).padStart(2,'0');}
function dualReportReason(reason){
  const reasons={no_qualified_adc_samples:'No ADC samples qualified.',report_missing:'The saved report is missing.',
    report_changed:'The saved report differs from its completion receipt.',
    report_unverified:'The saved report could not be verified.',invalid_report:'The saved report has invalid trigger records.'};
  return reasons[reason]||'The saved report could not be read.';
}
function dualPixelGrid(axes,inspect){
  const scroll=node('div',undefined,'dual-pixel-scroll');
  scroll.tabIndex=0;
  scroll.setAttribute('role','region');
  scroll.setAttribute('aria-label','Scrollable detector pixel grid');
  const table=node('table',undefined,'dual-pixel-table'),header=node('thead'),top=node('tr'),body=node('tbody');
  table.setAttribute('aria-label','Selected trigger counts by detector strip intersection');
  const xLabels=axes.x_contact_ids.map(id=>dualStripLabel('X',id)),yLabels=axes.y_contact_ids.map(id=>dualStripLabel('Y',id));
  const cells=yLabels.map(()=>[]);
  const arrows={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowDown:[0,-1],ArrowUp:[0,1]};
  let tabStop;
  function setTabStop(button){
    if(tabStop)tabStop.tabIndex=-1;
    tabStop=button;
    button.tabIndex=0;
  }
  top.append(node('th','Y / X'));
  for(const label of xLabels){
    const heading=node('th',label);heading.setAttribute('scope','col');top.append(heading);
  }
  header.append(top);
  for(let y=yLabels.length-1;y>=0;y--){
    const row=node('tr'),heading=node('th',yLabels[y]);heading.setAttribute('scope','row');row.append(heading);
    for(let x=0;x<xLabels.length;x++){
      const cell=node('td'),button=node('button');
      button.type='button';button.tabIndex=-1;
      if(!tabStop)setTabStop(button);
      button.onclick=()=>{setTabStop(button);return inspect({x:x+1,y:y+1});};
      button.onkeydown=event=>{
        const delta=arrows[event.key];
        if(!delta)return;
        event.preventDefault();
        const target=cells[y+delta[1]]?.[x+delta[0]]?.button;
        if(target){setTabStop(target);target.focus();}
      };
      cell.append(button);
      cells[y].push({cell,button});
      row.append(cell);
    }
    body.append(row);
  }
  table.append(header,body);scroll.append(table);
  function paint(counts,pixel){
    const maximum=Math.max(1,...counts.flat()),palette=['#eef3f5','#dceff1','#a9d8df','#246d80','#00485a'];
    for(const [y,row] of counts.entries())for(const [x,count] of row.entries()){
      const {cell,button}=cells[y][x],shade=Math.ceil(4*Math.sqrt(count/maximum));
      const label=xLabels[x]+' / '+yLabels[y]+' · '+count+' selected '+(count===1?'trigger':'triggers');
      cell.style.backgroundColor=palette[shade];cell.style.color=shade>=3?'#fff':'';
      cell.title=label;
      button.textContent=String(count);
      button.setAttribute('aria-label',label+' · Open pixel spectrum');
      button.setAttribute('aria-pressed',String(pixel?.x===x+1&&pixel?.y===y+1));
    }
  }
  return {scroll,paint};
}
function dualPixelMap(job){
  const {pixel_map:initialMap,counts}=job.result;
  const figure=node('div',undefined,'plot dual-pixel-map');
  figure.append(node('h3','Detector pixel counts'));
  if(!initialMap||!['available','empty'].includes(initialMap.status)){
    const reason=initialMap?.reason??(counts.qualified_triggers===null?'no_qualified_adc_samples':'report_unverified');
    figure.append(node('p','Pixel counts unavailable. '+dualReportReason(reason),'muted'));
    return figure;
  }
  const summary=node('p'),caption=node('p',undefined,'muted');
  const controls=node('div',undefined,'horizontal'),actions=node('div',undefined,'actions');
  const bounds=['Lower bound (keV, included)','Upper bound (keV, excluded)'].map(text=>{
    const label=node('label',text),input=node('input');
    input.type='number';input.step='any';
    label.append(input);controls.append(label);
    return input;
  });
  const apply=node('button','Apply energy interval'),reset=node('button','Show all energies');
  actions.append(apply,reset);
  const status=node('p',undefined,'muted'),spectrum=node('div');
  status.setAttribute('role','status');
  const grid=dualPixelGrid(initialMap.axes,pixel=>readSelection({window:requested.window,pixel}));
  figure.append(summary,controls,actions,status,grid.scroll,caption,spectrum);

  const all={window:null,pixel:null};
  let shown=all,requested=all,generation=0;
  function render(map,selection,pixelSpectrum,{pixel,window:range}){
    const {totals}=map,mapped=totals.mapped_single_pixel_triggers;
    const hitCount=totals.occupied_pixels+' of 256 pixels hit.';
    summary.textContent=range?selection.selected_single_pixel_triggers+' of '+selection.available_single_pixel_triggers+
      ' qualified single-pixel triggers in '+range[0]+' ≤ E < '+range[1]+' keV · '+hitCount:
      mapped+' of '+totals.qualified_triggers+' qualified triggers mapped · '+hitCount+
      ' The map counts one X–Y strip intersection per qualified single-pixel energy.';
    caption.textContent='X01 to X16 from left to right. Y16 to Y01 from top to bottom. '+
      (mapped?'Darker fill marks higher counts. ':'Every cell has zero selected triggers. ')+
      'Select a pixel for its full measured spectrum. Use arrow keys to move between pixels.';
    grid.paint(map.counts,pixel);
    spectrum.replaceChildren();
    if(pixelSpectrum){
      const title=dualStripLabel('X',pixel.x)+' / '+dualStripLabel('Y',pixel.y+17)+' slow-energy spectrum';
      const histogram=pixelSpectrum.spectrum;
      const total=histogram.entries;
      spectrum.append(node('p',total+' qualified single-pixel '+(total===1?'trigger':'triggers')+
        ' in the full spectrum. Current map count '+pixelSpectrum.selected_entries+'.'),dualSpectrum(histogram,total,
        {title,stage:'gegi_dual_pixel_energy',denominatorUnit:'qualified single-pixel triggers in this pixel',color:'#72529a'}));
    }
  }
  async function readSelection(wanted){
    const ticket=++generation;
    requested=wanted;
    if(!wanted.window&&!wanted.pixel){shown=all;render(initialMap,null,null,all);status.textContent='';return;}
    status.textContent='Reading the saved pixel counts and spectrum…';
    try{
      const query=new URLSearchParams({name:job.name,report_sha256:job.report_sha256});
      if(wanted.window){query.set('min_kev',wanted.window[0]);query.set('max_kev',wanted.window[1]);}
      if(wanted.pixel){query.set('x',wanted.pixel.x);query.set('y',wanted.pixel.y);}
      const reply=await api('/api/workflow/gegi-dual/pixel-energy?'+query);
      if(ticket!==generation||!figure.isConnected)return;
      const {selection,pixel_map:map,pixel_spectrum:pixel}=reply;
      if(reply.name!==job.name||reply.report_sha256!==job.report_sha256||
          selection?.min_keV!==(wanted.window?.[0]??null)||selection?.max_keV!==(wanted.window?.[1]??null)||
          (wanted.pixel?(pixel?.x_strip!==wanted.pixel.x||pixel?.y_strip!==wanted.pixel.y):pixel!==null)){
        throw Error('The saved result differs from the selected acquisition, interval or pixel. Reopen the acquisition.');
      }
      render(map,selection,pixel,wanted);
      shown=wanted;
      status.textContent='';
    }catch(e){
      if(ticket!==generation||!figure.isConnected)return;
      requested=shown;
      status.textContent=e.message;
    }
  }
  apply.onclick=()=>{
    const values=bounds.map(input=>input.value.trim()),window=values.map(Number);
    if(values.some(text=>!text)||!window.every(Number.isFinite)||window[0]>=window[1]){
      status.textContent='Enter two finite energies with the lower bound below the upper bound.';
      return;
    }
    return readSelection({window,pixel:requested.pixel});
  };
  for(const input of bounds)input.onkeydown=event=>{
    if(event.key==='Enter'){event.preventDefault();return apply.onclick();}
  };
  reset.onclick=()=>{for(const input of bounds)input.value='';return readSelection({window:null,pixel:requested.pixel});};
  render(initialMap,null,null,all);
  return figure;
}
function dualFeatureValue(value,unit='',signed=false){
  if(value===null)return 'Unavailable';
  const shown=Number(value.toPrecision(7));
  return (signed&&shown>0?'+':'')+shown+(unit?' '+unit:'');
}
function dualFeatureFace(axis,face){
  const contact=id=>dualStripLabel(axis,id)+' (contact '+id+')';
  const card=node('div',undefined,'plot');
  card.append(node('h3',contact(face.contact_id)),node('p','Collecting strip, slow · '+dualFeatureValue(face.slow_energy_keV,'keV')));
  if(Object.hasOwn(face,'preamp_cfd50_ns')){
    card.append(node('p','Preamplifier 50% constant-fraction time · '+
      (face.preamp_cfd50_ns===null?'Unavailable':dualFeatureValue(face.preamp_cfd50_ns,'ns',true)+' relative to trigger')));
  }
  for(const [label,neighbor] of [['Lower neighbor',face.low],['Higher neighbor',face.high]]){
    if(neighbor===null){card.append(node('p',label+' · Detector edge'));continue;}
    const flagLabels={fast_adc_saturation:'ADC saturation',fast_pileup:'Pileup',fast_window_truncated:'Fast window truncated'};
    const flags=neighbor.flags.map(flag=>flagLabels[flag]||flag.replaceAll('_',' '));
    card.append(node('p',label+' '+contact(neighbor.contact_id)+' · '+dualFeatureValue(neighbor.fast_keV_equiv,'keV-equivalent',true)
      +(flags.length?' · '+flags.join(', '):'')));
  }
  card.append(node('p','Fast ratio · '+dualFeatureValue(face.fast_ratio,'',true)));
  return card;
}
function dualNominalPosition(position){
  const panel=node('div');
  const descriptions={estimated:'All three detector coordinates were estimated.',partial:'Only some detector coordinates were estimated.',
    unavailable:'The calibration returned no coordinates for this trigger.',
    uncalibrated_pixel:'This X–Y pixel has no nominal position calibration.',
    unconfirmed_field:'The saved detector fields could not be matched to the position calibration.'};
  panel.append(node('h3','Nominal detector position'),node('p',descriptions[position.status]));
  const methods={direct_strip_calibration:'Direct strip calibration',family_template_transfer:'Strip-family template transfer'};
  const energies=position.tested_energies_keV??[250,662];
  const low=Math.min(...energies),high=Math.max(...energies);
  const support=!energies.length?'':low===high?'Tested at '+low+' keV.':'Tested range '+low+'–'+high+' keV.';
  if(position.method)panel.append(node('p',methods[position.method]+'. '+support,'muted'));
  if(position.axes){
    const reasons={ratio_outside_calibration:'fast ratio outside calibration',cfd_difference_outside_calibration:'timing difference outside calibration',
      depth_condition_unavailable:'depth estimate unavailable',collector_cfd_unavailable:'collector timing unavailable',
      neighbor_or_collector_signal_unavailable:'neighbor or collector signal unavailable'};
    const list=node('ul');
    for(const [axis,label] of [['x','X'],['y','Y'],['z','Z (depth)']]){
      const value=position.axes[axis];
      const measurement=value.position_mm===null?'Unavailable · '+(reasons[value.status]||value.status.replaceAll('_',' ')):
        value.position_mm.toFixed(3)+' mm';
      list.append(node('li',label+' · '+measurement));
    }
    panel.append(list);
  }
  if(position.energy_scope==='outside_tested_range'){
    const extrapolated=['estimated','partial'].includes(position.status);
    const scope=!energies.length?'Trigger energy is outside the tested energy support.':low===high
      ?'Trigger energy differs from the single tested '+low+' keV scale.'
      :'Trigger energy is outside the tested '+low+'–'+high+' keV range.';
    panel.append(node('p',scope+
      (extrapolated?' The displayed coordinates are extrapolations.':''),'muted'));
  }
  return panel;
}
function dualApparentDepth(depth){
  const reasons={outside_calibrated_cfd_range:'timing difference outside the calibrated range',
    collector_cfd_unavailable:'collector timing unavailable',unconfirmed_field:'detector field unconfirmed',
    readout_profile_mismatch:'readout profile differs from the calibration',
    insufficient_center_knots:'too few calibrated center depths',
    interior_center_knots_missing:'calibration has a gap between center depths',
    nonmonotonic_center_timing:'center timing does not give a unique depth',invalid_pixel:'invalid detector pixel'};
  const evidence={local_independent_off_center_check:'Independent off-center simulation check for this pixel',
    center_calibration_only:'Pixel-center simulation calibration only'};
  const value=depth.apparent_depth_mm===null?'Unavailable · '+reasons[depth.status]:
    dualFeatureValue(depth.apparent_depth_mm,'mm',true);
  const cfd=depth.cfd_x_minus_y_ns===null?'':' · CFD X − Y '+dualFeatureValue(depth.cfd_x_minus_y_ns,'ns',true);
  return 'Apparent CFD depth · '+value+cfd+(depth.evidence_level?' · '+evidence[depth.evidence_level]:'');
}
function dualTriggerPanel(job,view,{mode,title,description,showReadings}){
  const panel=node('details'),first=view.trigger,count=view.count;
  panel.append(node('summary',title),node('p',description,'muted'));
  const numberLabel={'single-pixel':'Single-pixel','two-strip':'Two-strip','acquisition-trigger':'Recorded'};
  const label=node('label',numberLabel[mode]+' trigger number (1–'+count+')');
  const input=node('input');
  input.type='number';input.min='1';input.max=String(count);input.step='1';input.value=String(first.ordinal);
  label.append(input);
  const calibrated=new Set(view.calibrated_ordinals||[]);
  let shortcut;
  if(calibrated.size){
    const fields=node('div',undefined,'horizontal'),pickLabel=node('label','Position estimate or attempt');
    shortcut=node('select');
    const empty=node('option','Choose a trigger number');empty.value='';
    shortcut.append(empty);
    for(const number of calibrated){const choice=node('option',String(number));choice.value=String(number);shortcut.append(choice);}
    shortcut.onchange=()=>{if(shortcut.value)return select(Number(shortcut.value));};
    pickLabel.append(shortcut);fields.append(label,pickLabel);panel.append(fields);
  }else panel.append(label);
  const navigation=node('div',undefined,'actions');
  const previous=node('button','Previous trigger'),next=node('button','Next trigger');
  navigation.append(previous,next);
  const status=node('p',undefined,'muted'), readings=node('div');
  status.setAttribute('role','status');
  panel.append(navigation,status,readings);
  let ordinal=first.ordinal,generation=0;
  function render(trigger){
    status.textContent='Trigger '+trigger.ordinal+' of '+count+' · '+trigger.trigger_time_ns+' ns after recording start · Slow energy '
      +dualFeatureValue(trigger.single_pixel_energy_keV??trigger.energy_keV,'keV');
    readings.replaceChildren();
    showReadings(readings,trigger);
  }
  function navigationState(){
    previous.disabled=ordinal===1;next.disabled=ordinal===count;
    if(shortcut)shortcut.value=calibrated.has(ordinal)?String(ordinal):'';
  }
  async function select(wanted){
    if(!Number.isSafeInteger(wanted)||wanted<1||wanted>count){
      input.value=String(ordinal);
      status.textContent='Enter a '+numberLabel[mode].toLowerCase()+' trigger number from 1 through '+count+'.';
      return;
    }
    ordinal=wanted;input.value=String(wanted);navigationState();
    const ticket=++generation;
    if(wanted===first.ordinal){render(first);return;}
    readings.replaceChildren();status.textContent='Reading trigger '+wanted+'…';
    try{
      const query=new URLSearchParams({name:job.name,report_sha256:job.report_sha256,ordinal:wanted});
      const reply=await api('/api/workflow/gegi-dual/'+mode+'?'+query);
      if(ticket!==generation||!panel.isConnected)return;
      if(reply.name!==job.name||reply.report_sha256!==job.report_sha256||reply.trigger?.ordinal!==wanted){
        throw Error('The selected acquisition or trigger changed. Reopen the acquisition.');
      }
      render(reply.trigger);
    }catch(e){if(ticket===generation&&panel.isConnected)status.textContent=e.message;}
  }
  previous.onclick=()=>select(ordinal-1);
  next.onclick=()=>select(ordinal+1);
  input.onchange=()=>select(Number(input.value));
  input.onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();return select(Number(input.value));}};
  render(first);navigationState();
  return panel;
}
function dualAcquisitionTriggerPanel(job){
  const view=job.result.acquisition_triggers;
  if(!view)return null;
  if(view.status!=='available')return node('p','Detailed recorded trigger outcomes are unavailable in this report.','muted');
  return dualTriggerPanel(job,view,{mode:'acquisition-trigger',title:'Inspect any recorded trigger',
    description:'Use the trigger number in the original acquisition, including triggers without an accepted energy.',
    showReadings:(target,trigger)=>{
      for(const face of ['X','Y']){
        const key=face.toLowerCase(),strips=trigger[key+'_collecting_strips'].map(id=>dualStripLabel(face,id));
        target.append(node('p',face+' collecting strips · '+(strips.join(', ')||'None')+' · Slow strip sum '+
          dualFeatureValue(trigger[key+'_sum_keV'],'keV')));
      }
      const guards=trigger.guard_contact_ids.map(id=>id===17?'X guard':'Y guard');
      target.append(node('p','Collecting guards · '+(guards.join(', ')||'None')+' · Rise ended '+
        (trigger.rise_end_ns-trigger.trigger_time_ns)+' ns after trigger'));
      for(const [label,flags] of [['Trigger',trigger.flags],['Event energy',trigger.event_energy_flags]]){
        if(flags.length)target.append(node('p',label+' flags · '+flags.map(f=>f.replaceAll('_',' ')).join(' · ')));
      }
    }});
}
function dualSinglePixelPanel(job){
  const features=job.result.single_pixel_features;
  if(features?.status!=='available'){
    const reasons={not_captured:'This saved acquisition predates capture of the fast neighbor readings.',
      no_qualified_single_pixel_energies:'This acquisition has no qualified single-pixel energies.',
      invalid_features:'The saved report has invalid fast and slow measurements.'};
    const reason=features?.reason??'report_unverified';
    return node('p','Single-pixel trigger measurements unavailable. '+(reasons[reason]||dualReportReason(reason)),'muted');
  }
  const [gateStart,gateEnd]=features.fast_area_gate_ns;
  return dualTriggerPanel(job,features,{mode:'single-pixel',title:'Inspect single-pixel trigger measurements',
    description:'Fast readings are signed integrals from '+gateStart+' to '+gateEnd+' ns relative to the trigger, in keV-equivalent. The dimensionless ratio divides (lower − higher) by the trigger’s slow energy.',
    showReadings:(target,trigger)=>{
      const faces=node('div',undefined,'dual-feature-faces');
      faces.append(dualFeatureFace('X',trigger.x),dualFeatureFace('Y',trigger.y));
      target.append(faces);
      if(trigger.nominal_position)target.append(dualNominalPosition(trigger.nominal_position));
      if(trigger.pixel_depth)target.append(node('p',dualApparentDepth(trigger.pixel_depth)),
        node('p','The estimate uses the detector midplane as zero and a timing table fit to isolated 500 keV simulated deposits.','muted'));
    }});
}
function dualFaceActivity(data){
  const time=data.time_ns,x=data.x_change_keV,y=data.y_change_keV,threshold=data.coincidence_threshold_keV;
  if(!Array.isArray(time)||time.length!==27||time.some((t,i)=>t!==-40+20*i)||
      ![x,y].every(face=>Array.isArray(face)&&face.length===time.length&&face.every(Number.isFinite))||
      !Number.isFinite(threshold)||!Array.isArray(data.groups))throw Error('Invalid saved-clock trigger response.');
  const content=node('div'),unit='keV per '+data.sample_period_ns+' ns sample';
  content.append(gegiTracePlot({time_ns:time,change:x},'change','Two-face trigger response',unit,{
    neighbor:{time_ns:time,change:y},names:['X face','Y face'],digital:true,triggerRelative:true,threshold,
    sampleCaption:'X face (solid) and Y face (dashed), including the guard on each face. Both responses must reach the dotted '+
      threshold+' '+unit+' threshold on the same sample. These curves are derived from the 34 sampled preamp voltages.'}));
  const rises=data.groups.filter(group=>group.coincident);
  for(const group of rises){
    const boundary=group.right_quiet_visible?'':' The window ends before a full quiet interval is visible.';
    content.append(node('p','Coincident rise · first visible active sample '+group.first_active_ns+' ns · both faces reach threshold at '+
      group.first_coincident_ns+' ns · last visible active sample '+group.last_active_ns+' ns.'+boundary,'muted'));
  }
  if(!rises.length)content.append(node('p','No simultaneous threshold crossing in the available samples.','muted'));
  content.append(node('p','The trigger groups nearby active samples into one rise. A separate rise needs '+
    data.quiet_samples+' consecutive samples with response magnitude at or below '+data.quiet_threshold_keV+' '+unit+
    ' on both faces. Several deposits can contribute to one rise.','muted'));
  if(data.saturated_contact_ids.length)content.append(node('p','The ADC reached its voltage limit on contacts '+
    data.saturated_contact_ids.join(', ')+'. The affected signals are clipped.','notice'));
  return content;
}
function dualADCPanel(job,trigger){
  const panel=node('details'),label=node('label','ADC signal to inspect');
  const selection=node('select'),status=node('p',undefined,'muted'),target=node('div');
  status.setAttribute('role','status');
  const name=id=>dualStripLabel(id<=16?'X':'Y',id);
  for(const {contact_id:id,collecting} of trigger.adc_contacts){
    const option=node('option',name(id)+' · '+(collecting?'Collector':'Neighbor'));
    option.value=String(id);selection.append(option);
  }
  const faces=node('option','Trigger response on both faces');faces.value='faces';selection.append(faces);
  selection.value=String(trigger.adc_contacts.find(row=>row.collecting).contact_id);
  label.append(selection);panel.append(node('summary','Inspect simulated ADC samples'),label,status,target);
  const messages={not_captured:'This acquisition has no saved ADC windows.',
    excluded_history:'This window overlaps time excluded for uncertain signal history.',
    outside_live_time:'This window extends beyond the recorded ADC samples.',
    unverified:'The saved ADC window could not be verified for this acquisition.'};
  let generation=0;
  async function load(){
    const ticket=++generation;
    if(!panel.open)return;
    const faceView=selection.value==='faces',contact=faceView?null:Number(selection.value);
    status.textContent=faceView?'Reading both detector faces…':'Reading '+name(contact)+' ADC samples…';target.replaceChildren();
    try{
      const query=new URLSearchParams({name:job.name,report_sha256:job.report_sha256,ordinal:trigger.ordinal});
      if(!faceView)query.set('contact_id',contact);
      const route=faceView?'two-strip-activity':'two-strip-adc';
      const reply=await api('/api/workflow/gegi-dual/'+route+'?'+query);
      if(ticket!==generation||!panel.isConnected||!panel.open)return;
      if(reply.name!==job.name||reply.report_sha256!==job.report_sha256||reply.ordinal!==trigger.ordinal||
          (!faceView&&reply.contact_id!==contact)||reply.trigger_time_ns!==trigger.trigger_time_ns){
        throw Error('The saved ADC window does not match the current trigger and strip.');
      }
      if(reply.status!=='captured'){
        status.textContent=messages[reply.status]||'Saved ADC samples are unavailable.';
        return;
      }
      if(faceView){
        target.append(dualFaceActivity(reply.face_activity));status.textContent='';return;
      }
      const time=reply.relative_time_ns,volts=reply.preamp_V;
      if(!Array.isArray(time)||time.length!==29||time.some((sample,i)=>sample!==-80+20*i)||
          !Array.isArray(volts)||volts.length!==time.length||!volts.every(Number.isFinite))throw Error(messages.unverified);
      status.textContent='';
      target.append(gegiTracePlot({time_ns:time,preamp_V:volts},'preamp_V',name(contact)+' sampled preamplifier','V',
        {digital:true,triggerRelative:true,sampleCaption:time.length+' saved ADC samples. Markers show the decoded voltages.'}));
    }catch(error){if(ticket===generation&&panel.isConnected&&panel.open)status.textContent=error.message;}
  }
  selection.onchange=load;panel.ontoggle=load;
  return panel;
}
function dualTwoStripPanel(job){
  const view=job.result.two_strip_pairings;
  if(!view)return null;
  if(view.status==='empty')return node('p','No qualified triggers recorded two collecting strips on each face.','muted');
  if(view.status!=='available')return node('p','The saved two-strip pairings could not be read.','muted');
  return dualTriggerPanel(job,view,{mode:'two-strip',title:'Inspect two-strip trigger pairings ('+view.count+')',
    description:'These triggers have two collecting strips on each face and a qualified slow energy. Pileup can produce the same strip pattern.',
    showReadings:(target,trigger)=>{
      const pairs=trigger.two_strip_pairings;
      const status=['incompatible_energies','unique_energy_pairing','ambiguous_energy_pairing'][pairs.compatible_pairing_count];
      renderGeGIDigitalPairs(null,target,{...pairs,status,compton_order_scope:true},true);
      if(pairs.pairings.some(pairing=>pairing.pixel_depths)){
        const overlapping=pairs.flags.some(flag=>flag==='overlapping_x_neighborhoods'||flag==='overlapping_y_neighborhoods');
        target.append(node('p','Each apparent depth uses the displayed X–Y assignment and a timing table for isolated 500 keV simulated deposits.','muted'));
        if(overlapping)target.append(node('p','The strip neighborhoods overlap. In the simultaneous-deposit simulation, depth RMS error was 0.660 mm for 32 nearby sites and 0.074 mm for 36 sites with separate neighborhoods.','muted'));
      }
      if(pairs.flags.length)target.append(node('p','Fast-neighbor geometry · '+pairs.flags.map(flag=>flag.replaceAll('_',' ')).join(' · '),'muted'));
      if(trigger.adc_contacts?.length)target.append(dualADCPanel(job,trigger));
    }});
}
function dualPlaneMap(grid, layer, crop){
  const {x_mm:savedX,y_mm:savedY,step_mm:step,assumed_z_mm:z}=grid;
  const inset=length=>crop?Math.min(Math.round(length/4),Math.floor((length-1)/2)):0;
  const left=inset(savedX.length),right=savedX.length-left,bottom=inset(savedY.length),top=savedY.length-bottom;
  const x=savedX.slice(left,right),y=savedY.slice(bottom,top);
  const figure=node('figure',undefined,'plot dual-plane-figure');
  const axes=node('div',undefined,'dual-plane-axes'),plot=node('canvas');
  const format=value=>Number(value.toPrecision(5)).toString();
  const edges=values=>[values[0]-step/2,values.at(-1)+step/2];
  const footprint=(xs,ys)=>'X '+edges(xs).map(format).join(' to ')+' mm · Y '+edges(ys).map(format).join(' to ')+' mm';
  function ticks(values,vertical){
    const [low,high]=edges(values);
    const labels=[low,(low+high)/2,high].map(value=>node('span',format(value)));
    const axis=node('div',undefined,vertical?'dual-plane-y':'dual-plane-x');
    axis.setAttribute('aria-hidden','true');axis.append(...(vertical?labels.reverse():labels));
    return axis;
  }
  plot.width=x.length;plot.height=y.length;
  plot.setAttribute('role','img');
  plot.setAttribute('aria-label','Backprojection '+(crop?'crop ':'')+'at z = '+z+' mm. X increases right from '+
    edges(x).map(format).join(' to ')+' mm. Y increases up from '+edges(y).map(format).join(' to ')+' mm.');
  const context=plot.getContext('2d'),image=context.createImageData(x.length,y.length);
  let maximum=0,peakX=0,peakY=0,inside=0,outside=0;
  const visible=(i,j)=>i>=left&&i<right&&j>=bottom&&j<top;
  for(const [j,row] of layer.mass.entries())for(const [i,mass] of row.entries()){
    if(mass>maximum){maximum=mass;peakX=i;peakY=j;}
    if(visible(i,j))inside+=mass;
    else outside+=mass;
  }
  for(let j=bottom;j<top;j++)for(let i=left;i<right;i++){
    const fraction=maximum?layer.mass[j][i]/maximum:0, offset=((top-1-j)*x.length+i-left)*4;
    image.data.set([242-230*fraction,247-156*fraction,249-129*fraction,255],offset);
  }
  context.putImageData(image,0,0);
  const yLabel=node('span','Y (mm)','dual-plane-y-label'),xLabel=node('span','X (mm)','dual-plane-x-label');
  axes.append(yLabel,ticks(y,true),plot,ticks(x,false),xLabel);figure.append(axes);
  const caption=node('figcaption',undefined,'muted');
  const shown=crop?' Showing '+footprint(x,y)+' (whole saved cells).':'';
  caption.append(node('div','Saved footprint '+footprint(savedX,savedY)+'.'+shown+
    ' Grid spacing '+format(step)+' × '+format(step)+' mm.'));
  caption.append(node('div','Projected weight in nominal trigger units · '+format(layer.projected_mass)+' total · '+
    format(inside)+' inside view · '+format(outside)+' outside view.'));
  if(crop)caption.append(node('div','The crop keeps the saved cell weights. Outside-view weight comes from saved cells hidden by the crop.'));
  if(maximum){
    const edge=peakX===0||peakX===savedX.length-1||peakY===0||peakY===savedY.length-1;
    caption.append(node('div','Brightest saved cell ('+format(savedX[peakX])+', '+format(savedY[peakY])+') mm'+
      (edge?' · saved image edge':'')+(visible(peakX,peakY)?'':' · outside crop')+'.'));
  }
  caption.append(node('div',maximum?'Shared full-view color scale from 0 to '+format(maximum)+' nominal trigger units per cell.':
    'This window has no projected trigger mass.'));
  figure.append(caption);
  return figure;
}
function dualPlanePanel(job){
  if(job.result.measured_plane?.status!=='saved')return null;
  const details=node('details'),body=node('div'),status=node('p','','notice');
  const labels={saved:'Primary saved map','uniform-area':'Uniform area','uniform-solid-angle':'Uniform solid angle'};
  const variants=job.result.measured_plane.variants??['saved'];
  const priorChoice=node('select');
  for(const variant of variants){
    const option=node('option',labels[variant]);option.value=variant;priorChoice.append(option);
  }
  priorChoice.value=variants[0];
  status.setAttribute('role','status');
  details.append(node('summary','Measured Compton backprojection on a plane'));
  if(variants.length>1){
    const priorLabel=node('label','Saved plane map');priorLabel.append(priorChoice);details.append(priorLabel);
  }
  details.append(status,body);
  let request=0,opened=false,selectedWindow='all',selectedView='full';
  details.ontoggle=()=>{if(details.open&&!opened)return load();};
  priorChoice.onchange=load;
  async function load(){
    const generation=++request,variant=priorChoice.value;
    const current=()=>dualJob===job&&request===generation;
    opened=true;status.textContent='Opening the saved plane…';body.replaceChildren();
    try{
      const query=new URLSearchParams({name:job.name,report_sha256:job.report_sha256});
      if(variant!=='saved')query.set('prior',variant);
      const reply=await api('/api/workflow/gegi-dual/plane?'+query);
      if(!current())return;
      if(reply.name!==job.name||reply.report_sha256!==job.report_sha256)throw Error('The plane does not match the opened acquisition.');
      const {grid,selection,layers,model}=reply;
      if(variant!=='saved'&&model.plane_prior!==variant)throw Error('The plane does not match the selected prior.');
      if(variant==='saved')priorChoice.children[0].textContent=labels.saved+' · '+labels[model.plane_prior];
      const origin=model.plane_prior_reference_origin_mm;
      const prior=origin?'Uniform solid angle from detector origin ('+origin.join(', ')+') mm.':
        'Uniform area (equal weight per unit area).';
      const coverage=origin?', which subtends '+Number(model.plane_prior_coverage_sr.toPrecision(5))+' sr at that origin.':'.';
      const controls=node('div',undefined,'dual-feature-faces');
      const label=node('label','Measured energy window'),windowChoice=node('select'),plot=node('div');
      const viewLabel=node('label','Map view'),viewChoice=node('select');
      const full=node('option','Full saved footprint'),crop=node('option','Center half-width crop');
      full.value='full';crop.value='crop';crop.disabled=Math.max(grid.x_mm.length,grid.y_mm.length)===2;
      viewChoice.append(full,crop);viewChoice.value=crop.disabled?'full':selectedView;viewLabel.append(viewChoice);controls.append(label,viewLabel);
      const summary=node('p','','notice');summary.setAttribute('role','status');
      const keys=Object.keys(layers).filter(key=>key!=='all'&&key!=='other_energy').sort((a,b)=>parseFloat(a)-parseFloat(b));
      for(const key of ['all',...keys,'other_energy']){
        const text=key==='all'?'All measured energies':key==='other_energy'?'Outside the line windows':'Around '+parseFloat(key)+' keV';
        const option=node('option',text);option.value=key;windowChoice.append(option);
      }
      windowChoice.value=Object.hasOwn(layers,selectedWindow)?selectedWindow:'all';label.append(windowChoice);
      body.append(node('p','Assumed plane z = '+grid.assumed_z_mm+' mm in detector coordinates. '+
        selection.two_strip_triggers+' two-strip triggers among '+selection.qualified_energies+' measured energies and '+
        selection.qualified_triggers+' qualified triggers.'),
        node('p','Saved plane prior · '+prior+' Each cone was normalized over the full saved footprint'+coverage),
        controls,node('p',selection.energy_windows,'muted'),summary,plot,
        node('p',model.geometry+' '+model.ambiguity.replace('Unresolved weight remains outside the map',
          'Unresolved weight is recorded separately'),'muted'),
        node('p',model.limits.replace('displayed footprint','reconstruction footprint'),'muted'));
      function paint(){
        selectedWindow=windowChoice.value;selectedView=viewChoice.value;
        const layer=layers[selectedWindow];
        const mass=value=>Number(value.toPrecision(5));
        summary.textContent=layer.triggers+' triggers in this window · '+layer.triggers_with_geometry+
          ' with projected geometry · '+layer.hypotheses+' of '+layer.allowed_hypotheses+' allowed alternatives projected. '+
          'Nominal trigger units: '+mass(layer.projected_mass)+' projected, '+mass(layer.unresolved_mass)+' unresolved.';
        plot.replaceChildren(dualPlaneMap(grid,layer,selectedView==='crop'));
      }
      windowChoice.onchange=paint;viewChoice.onchange=paint;paint();status.textContent='';
    }catch(error){if(current()){opened=false;body.replaceChildren();status.textContent=error.message;}}
  }
  return details;
}
function showDualJob(job){
  dualJob=job;
  const {result,...receipt}=job;
  $('gegi-dual-receipt').textContent=JSON.stringify({...receipt,...(result?{counts:result.counts,exposure:result.exposure,
    trigger_profile_settings:result.trigger_profile}:{})},null,2);
  const content=$('gegi-dual-results');content.replaceChildren();
  const option=Array.from($('gegi-dual-job').children).find(item=>item.value===job.name);
  if(option)option.textContent=job.name+' · '+job.status;
  dualStatus(job.name+' · '+(job.status==='running'?'replaying the saved acquisition…':job.status)+(job.error?' · '+job.error:''),!!job.error);
  if(result){
    const c=result.counts,t=result.exposure;
    content.append(node('p',job.output,'muted'));
    content.append(node('p',c.initial_parents_in_live_time+' initial parents in live time · '+c.deposit_groups+' Ge deposit groups · '+c.right_censored_deposit_groups+' extend beyond the recording · '+c.native_unavailable_groups+' lacked native response · '+c.prehistory_unqualified_groups+' had unqualified signal history.'));
    const sources=node('ul');
    for(const [index,source] of result.sources.entries()){
      const library=job.sources[index];
      sources.append(node('li',library.isotope+' · ['+library.source_position_mm.join(', ')+'] mm · '+job.activities_bq[index]+' Bq · '+source.parents+' parents ('+source.zero_parents+' zero-deposit library marks) · '+source.deposit_groups+' Ge groups starting in the exposure.'));
    }
    content.append(sources);
    content.append(node('p',metricValue(t.qualified_adc_live_time_ns/1e9)+' s of '+metricValue(t.clock_live_time_ns/1e9)+' s qualified for ADC analysis.'));
    const trigger=result.trigger_profile;
    if(trigger)content.append(node('p',(trigger.id==='low-energy'?'Low-energy':'Standard')+' trigger · '+
      trigger.coincidence_threshold_keV_per_sample+' keV-equivalent per '+trigger.sample_period_ns+' ns ADC sample on both faces · '+
      'Quiet threshold '+trigger.quiet_threshold_keV_per_sample+' keV-equivalent per sample.'));
    if(c.qualified_triggers===null){content.append(node('p','Trigger and energy totals are unknown because no ADC samples qualified.','muted'));}
    else{
      content.append(node('p',c.qualified_triggers+' qualified triggers · '+c.single_pixel_energies+' single-pixel energies · '+c.additional_multi_strip_energies+' additional multi-strip energies · '+c.triggers_without_energy+' without an energy.'));
      if(result.spectra?.combined)content.append(dualSpectrum(result.spectra.combined,c.qualified_triggers));
    }
    const recorded=dualAcquisitionTriggerPanel(job);
    if(recorded)content.append(recorded);
    content.append(dualSinglePixelPanel(job));
    const twoStrip=dualTwoStripPanel(job);
    if(twoStrip)content.append(twoStrip);
    const plane=dualPlanePanel(job);
    if(plane)content.append(plane);
    else if(result.two_strip_pairings?.status==='available'){
      const instructions=node('a','Create a measured plane map');
      instructions.href='https://kunming-cn.github.io/END2END_Ge_Simulation/guide.html#gegi-plane-reconstruction';
      instructions.target='_blank';instructions.rel='noreferrer';
      const hint=node('p');hint.append(instructions);content.append(hint);
    }
    content.append(dualPixelMap(job));
  }
  dualControls();
}
async function inspectDualJob(name){
  const generation=++dualGeneration;
  try{
    const job=await api('/api/workflow/gegi-dual/state?'+new URLSearchParams({name}));
    if(generation===dualGeneration&&job.name===name)showDualJob(job);
  }catch(e){if(generation===dualGeneration)dualStatus(e.message,true);}
}
function dualSetting(id,label,min,exclusive=false){
  const raw=$(id).value.trim(),value=Number(raw);
  if(!raw||!Number.isFinite(value)||(exclusive?value<=min:value<min))throw Error(label);
  return value;
}
async function startDualAcquisition(){
  dualBusy=true;dualControls();
  try{
    const activities_bq=['a','b'].map(side=>dualSetting('gegi-dual-activity-'+side,'Enter a nonnegative activity in Bq for each library.',0));
    const live_time_s=dualSetting('gegi-dual-duration','Enter a positive duration in seconds.',0,true),seed=$('gegi-dual-seed').value.trim();
    if(!/^[0-9]{1,20}$/.test(seed)||BigInt(seed)>18446744073709551615n)throw Error('Enter an integer seed from 0 through 18446744073709551615.');
    ++dualGeneration;
    const job=await api('/api/workflow/gegi-dual/start',{source_ids:dualSourceIds(),activities_bq,live_time_s,seed,
      name:$('gegi-dual-name').value.trim(),trigger_profile:$('gegi-dual-trigger-profile').value});
    showDualJob(job);
    const selection=$('gegi-dual-job');
    const option=node('option',job.name+' · '+job.status);option.value=job.name;selection.append(option);selection.value=job.name;
  }catch(e){dualStatus(e.message,true);}finally{dualBusy=false;dualControls();}
}
$('gegi-dual-refresh').onclick=refreshDualSources;
$('gegi-dual-source-a').onchange=$('gegi-dual-source-b').onchange=dualControls;
$('gegi-dual-start').onclick=startDualAcquisition;
$('gegi-dual-job').onchange=()=>{
  ++dualGeneration;dualJob=null;$('gegi-dual-receipt').textContent='No acquisition selected.';$('gegi-dual-results').replaceChildren();
  const name=$('gegi-dual-job').value;
  if(name){dualStatus('Reading the saved acquisition…');return inspectDualJob(name);}
  dualStatus('Choose an acquisition to view its saved result.');
};

function sourceStudyStatus(text,error=false){$('gegi-study-status').textContent=text;$('gegi-study-status').className='notice '+(error?'error':'');}
function sourceStudyControls(){
  const blocked=sourceStudyBusy||busy||active||trashBusy;
  const archived=sourceStudy?sourceStudy.archived===true:$('gegi-study-list').value==='archived';
  const finite=$('gegi-study-finite-source');
  if(finite)finite.disabled=blocked||archived;
  const mixed=$('gegi-study-mixed-rates');
  if(mixed)mixed.disabled=blocked||archived;
  const jointPosition=$('gegi-study-population-position');
  if(jointPosition)jointPosition.disabled=blocked||archived;
  const projectedRates=$('gegi-study-projected-rates');
  if(projectedRates)projectedRates.disabled=blocked||archived;
  const incidentButton=$('gegi-study-incident-source');
  if(incidentButton){
    const input=$('gegi-study-incident-name');
    input.disabled=blocked||archived;
    incidentButton.disabled=blocked||archived||!input.value.trim()||input.value.trim()===sourceStudy?.name;
  }
  const pointRows=sourceStudyPointRows(),pointsFilled=pointRows.length>0&&pointRows.every(row=>Array.from(row.querySelectorAll('input')).every(input=>input.value.trim()));
  $('gegi-study-add-source-point').disabled=sourceStudyBusy;
  for(const row of pointRows){for(const input of row.querySelectorAll('input'))input.disabled=sourceStudyBusy;row.querySelector('button').disabled=sourceStudyBusy||pointRows.length===1;}
  $('gegi-study-name').disabled=sourceStudyBusy;
  $('gegi-study-list').disabled=sourceStudyBusy;
  $('gegi-study-refresh').disabled=sourceStudyBusy;
  $('gegi-study-register').disabled=sourceStudyBusy||!$('gegi-study-register-name').value.trim()||!$('gegi-study-manifest').value.trim();
  $('gegi-study-holdout').disabled=$('gegi-study-register').disabled;
  $('gegi-study-configuration-acquisition').disabled=sourceStudyBusy;
  $('gegi-study-prepared-input').disabled=sourceStudyBusy;
  $('gegi-study-configure').disabled=blocked||!$('gegi-study-configuration-name').value.trim()||!selectedSourceStudyAcquisition()||selectedSourceStudyPrepared()?.status!=='available';
  $('gegi-study-preparation-acquisition').disabled=sourceStudyBusy;
  $('gegi-study-model-profile').disabled=sourceStudyBusy;
  $('gegi-study-preparation-calibration').disabled=sourceStudyBusy;
  $('gegi-study-import-model').disabled=blocked||!$('gegi-study-model-bundle').value.trim();
  for(const id of ['gegi-study-mixture-name','gegi-study-mixture-cs','gegi-study-mixture-co',
                   'gegi-study-mixture-weight-cs','gegi-study-mixture-weight-co1','gegi-study-mixture-weight-co2'])$(id).disabled=sourceStudyBusy;
  const mixtureWeights=['gegi-study-mixture-weight-cs','gegi-study-mixture-weight-co1','gegi-study-mixture-weight-co2'];
  $('gegi-study-compose-model').disabled=blocked||!$('gegi-study-mixture-name').value.trim()||
    !$('gegi-study-mixture-cs').value||!$('gegi-study-mixture-co').value||
    !mixtureWeights.every(id=>$(id).value.trim()&&Number.isFinite(Number($(id).value))&&Number($(id).value)>0);
  $('gegi-study-use-original-ids').disabled=sourceStudyBusy||!selectedSourceStudyPreparationAcquisition();
  $('gegi-study-prepare').disabled=blocked||!$('gegi-study-preparation-name').value.trim()||!selectedSourceStudyPreparationAcquisition()||!selectedSourceStudyProfile()||!selectedSourceStudyPreparationCalibration()||
    !pointsFilled||!['gegi-study-preparation-ids','gegi-study-samples-per-stratum','gegi-study-seed-base','gegi-study-noise-draws','gegi-study-energy-steps'].every(id=>$(id).value.trim());
  $('gegi-study-start').disabled=blocked||archived||sourceStudy?.status!=='ready';
  $('gegi-study-stop').disabled=sourceStudyBusy||sourceStudy?.status!=='running';
  $('gegi-study-resume').disabled=blocked||archived||!['stopped','interrupted','failed'].includes(sourceStudy?.status);
  $('gegi-study-open').disabled=sourceStudyBusy||!sourceStudy||sourceStudy.status==='invalid';
  $('gegi-study-archive').hidden=archived;$('gegi-study-restore').hidden=!archived;
  $('gegi-study-archive').disabled=sourceStudyBusy||!sourceStudy||archived||['running','stop_requested'].includes(sourceStudy?.status);
  $('gegi-study-restore').disabled=sourceStudyBusy||!sourceStudy||!archived;
  $('gegi-study-spatial-mixture-name').disabled=sourceStudyBusy;
  const spatialInputs=Array.from($('gegi-study-spatial-mixture-weights').querySelectorAll('input'));
  for(const input of spatialInputs)input.disabled=sourceStudyBusy;
  $('gegi-study-mix-saved').disabled=blocked||!sourceStudy||sourceStudy.status==='invalid'||
    !$('gegi-study-spatial-mixture-name').value.trim()||spatialInputs.length!==(sourceStudy?.config?.source_points?.length||0)||
    !spatialInputs.length||!spatialInputs.every(input=>input.value.trim()&&Number.isFinite(Number(input.value))&&Number(input.value)>0);
  $('gegi-study-independent-name').disabled=sourceStudyBusy;
  $('gegi-study-independent-model').disabled=sourceStudyBusy;
  const hasSpatialMixture=(sourceStudy?.config?.artifacts||[]).some(row=>row.kind==='gegi_saved_spatial_single_photon_mixture_v1');
  $('gegi-study-independent-save').disabled=sourceStudyBusy||!sourceStudy||sourceStudy.status==='invalid'||!hasSpatialMixture||
    !$('gegi-study-independent-name').value.trim()||!$('gegi-study-independent-model').value;
  for(const id of ['gegi-study-fraction-name','gegi-study-fraction-first','gegi-study-fraction-second','gegi-study-fraction-grid'])$(id).disabled=sourceStudyBusy;
  const hasIndependentModel=(sourceStudy?.config?.artifacts||[]).some(row=>row.kind==='gegi_independent_isolated_event_likelihood_v1');
  $('gegi-study-fraction-save').disabled=sourceStudyBusy||!sourceStudy||sourceStudy.status==='invalid'||!hasIndependentModel||
    !$('gegi-study-fraction-name').value.trim()||!$('gegi-study-fraction-first').value||!$('gegi-study-fraction-second').value||
    $('gegi-study-fraction-first').value===$('gegi-study-fraction-second').value||!$('gegi-study-fraction-grid').value.trim();
  $('gegi-study-background-name').disabled=sourceStudyBusy;
  $('gegi-study-background-refresh').disabled=sourceStudyBusy||!sourceStudy||sourceStudy.status==='invalid';
  const backgroundRows=Array.from($('gegi-study-background-cases').querySelectorAll('[data-background-case]'));
  for(const row of backgroundRows){
    const checked=row.querySelector('[data-background-selected]'),weight=row.querySelector('[data-background-prior]');
    checked.disabled=sourceStudyBusy;weight.disabled=sourceStudyBusy||!checked.checked;
  }
  const selectedBackground=backgroundRows.filter(row=>row.querySelector('[data-background-selected]').checked);
  $('gegi-study-background-save').disabled=sourceStudyBusy||!sourceStudy||sourceStudy.status==='invalid'||
    !$('gegi-study-background-name').value.trim()||selectedBackground.length<2||
    !selectedBackground.every(row=>{const value=row.querySelector('[data-background-prior]').value.trim();return value&&Number.isFinite(Number(value))&&Number(value)>0;});
  $('gegi-study-parent-source-name').disabled=sourceStudyBusy;
  $('gegi-study-parent-source-refresh').disabled=sourceStudyBusy||!sourceStudy||sourceStudy.status==='invalid';
  const parentRows=Array.from($('gegi-study-parent-source-components').querySelectorAll('[data-parent-source]'));
  for(const row of parentRows){const checked=row.querySelector('[data-parent-source-selected]'),weight=row.querySelector('[data-parent-source-weight]');checked.disabled=sourceStudyBusy;weight.disabled=sourceStudyBusy||!checked.checked;}
  const selectedParents=parentRows.filter(row=>row.querySelector('[data-parent-source-selected]').checked);
  $('gegi-study-parent-source-save').disabled=sourceStudyBusy||!sourceStudy||sourceStudy.status==='invalid'||
    !$('gegi-study-parent-source-name').value.trim()||selectedParents.length<2||
    new Set(selectedParents.map(row=>row.dataset.parentLibrary)).size!==selectedParents.length||
    !selectedParents.every(row=>{const value=row.querySelector('[data-parent-source-weight]').value.trim();return value&&Number.isFinite(Number(value))&&Number(value)>0;});
}
function renderSourceStudyList(){
  const prior=$('gegi-study-name').value,archived=$('gegi-study-list').value==='archived';
  const rows=sourceStudyEntries.filter(row=>(row.archived===true)===archived);
  options('gegi-study-name',[{id:'',label:'Choose a study'},...rows.map(row=>({id:row.name,label:row.name+' · '+row.status.replaceAll('_',' ')}))]);
  $('gegi-study-name').value=rows.some(row=>row.name===prior)?prior:'';
  if(sourceStudy&&!rows.some(row=>row.name===sourceStudy.name)){
    ++sourceStudyGeneration;sourceStudy=null;$('gegi-study-stages').replaceChildren();$('gegi-study-results').replaceChildren();
  }
  if(!$('gegi-study-name').value)sourceStudyStatus(rows.length+' '+(archived?'archived':'active')+' studies. Choose a saved study.');
  sourceStudyControls();
}
function sourceStudyContext(){
  $('gegi-study-context').textContent=candidateJob?
    'Opened acquisition: '+candidateJob.name+'. Create a study with a matching prepared input below.':
    'Open a GeGI acquisition above to inspect its candidates and saved interactions.';
}
function sourceStudyModelDescription(){
  const model=sourceStudyModels.find(row=>row.id===$('gegi-study-source-model').value);
  $('gegi-study-model-description').textContent=model?model.title+' · '+model.status.replaceAll('_',' ')+'. Supported: '+model.supported.join(' ')+' Unsupported: '+model.unsupported.join(' ')+' A saved study keeps its declared source model.':
    'A saved study keeps its declared source model.';
}
async function refreshSourceStudies(){
  const generation=++sourceStudyOptionsGeneration,prior=$('gegi-study-name').value;
  sourceStudyBusy=true;sourceStudyControls();
  try{
    const [reply,configuration,preparation]=await Promise.all([api('/api/workflow/gegi-studies/options'),api('/api/workflow/gegi-studies/configuration-options'),api('/api/workflow/gegi-studies/preparation-options')]);
    if(generation!==sourceStudyOptionsGeneration)return;
    sourceStudyEntries=reply.studies;renderSourceStudyList();
    sourceStudyModels=reply.source_models;
    const model=$('gegi-study-source-model').value;
    options('gegi-study-source-model',[{id:'',label:'Choose a source model'},...sourceStudyModels.map(row=>({id:row.id,label:row.title+' · '+row.status.replaceAll('_',' ')}))]);
    $('gegi-study-source-model').value=sourceStudyModels.some(row=>row.id===model)?model:sourceStudyModels[0]?.id||'';
    showSourceStudyConfiguration(configuration);
    showSourceStudyPreparation(preparation);
    sourceStudyModelDescription();sourceStudyContext();
    if(!prior)sourceStudyStatus(sourceStudyEntries.filter(row=>(row.archived===true)===($('gegi-study-list').value==='archived')).length+' '+($('gegi-study-list').value==='archived'?'archived':'active')+' studies. Choose one or create a study above.');
    else if($('gegi-study-name').value===prior)await inspectSourceStudy(prior);
  }catch(error){if(generation===sourceStudyOptionsGeneration)sourceStudyStatus(error.message,true);}
  finally{if(generation===sourceStudyOptionsGeneration){sourceStudyBusy=false;sourceStudyControls();}}
}
function selectedSourceStudyAcquisition(){return sourceStudyConfiguration.acquisitions.find(row=>row.name===$('gegi-study-configuration-acquisition').value);}
function selectedSourceStudyPrepared(){return sourceStudyConfiguration.prepared_inputs.find(row=>row.id===$('gegi-study-prepared-input').value);}
function selectedSourceStudyPreparationAcquisition(){return sourceStudyPreparation.acquisitions.find(row=>row.name===$('gegi-study-preparation-acquisition').value);}
function selectedSourceStudyProfile(){return sourceStudyPreparation.model_profiles.find(row=>row.id===$('gegi-study-model-profile').value);}
function selectedSourceStudyPreparationCalibration(){return sourceStudyPreparation.calibrations.find(row=>row.id===$('gegi-study-preparation-calibration').value);}
function sourceStudyPreparationIds(){
  const text=$('gegi-study-preparation-ids').value.trim();if(!text)return [];
  const ids=text.split(/[\s,]+/).map(value=>exactInteger(value,'Original trigger ID'));
  if(new Set(ids).size!==ids.length)throw Error('Enter each original trigger ID once.');
  return ids.sort((a,b)=>a-b);
}
function sourceStudyPointRows(){return Array.from($('gegi-study-source-points').children);}
function addSourceStudyPoint(){
  const row=node('div',undefined,'horizontal');
  for(const [key,title]of [['id','Source ID'],['x','Source x · mm'],['y','Source y · mm'],['z','Source z · mm']]){
    const label=node('label',title),input=node('input');input.type=key==='id'?'text':'number';input.autocomplete='off';input.dataset.sourceCoordinate=key;
    if(key!=='id')input.step='any';input.oninput=sourceStudyControls;label.append(input);row.append(label);
  }
  const remove=node('button','Remove position');remove.type='button';
  remove.onclick=()=>{if(sourceStudyPointRows().length>1){row.remove();sourceStudyControls();}};
  row.append(remove);$('gegi-study-source-points').append(row);sourceStudyControls();
}
function sourceStudySourcePoints(){
  const points=sourceStudyPointRows().map(row=>{
    const id=row.querySelector('[data-source-coordinate="id"]').value.trim();if(!id)throw Error('Give every source position an ID.');
    const source_mm=['x','y','z'].map(axis=>{
      const text=row.querySelector('[data-source-coordinate="'+axis+'"]').value.trim();
      if(!text||!Number.isFinite(Number(text)))throw Error('Enter all three coordinates for source position '+id+' explicitly in mm.');return Number(text);
    });return {id,source_mm};
  });
  if(!points.length)throw Error('Keep at least one source position.');
  if(new Set(points.map(point=>point.id)).size!==points.length)throw Error('Give each source position a unique ID.');
  return points;
}
function showSourceStudyPreparation(preparation){
  sourceStudyPreparation=preparation;
  const prior=$('gegi-study-preparation-acquisition').value,profile=$('gegi-study-model-profile').value,calibration=$('gegi-study-preparation-calibration').value;
  options('gegi-study-preparation-acquisition',[{id:'',label:'Choose an acquisition'},...preparation.acquisitions.map(row=>({id:row.name,label:row.label}))]);
  const current=preparation.acquisitions.find(row=>row.name===candidateJob?.name&&row.report_sha256===candidateJob?.report_sha256);
  $('gegi-study-preparation-acquisition').value=preparation.acquisitions.some(row=>row.name===prior)?prior:current?.name||'';
  options('gegi-study-model-profile',[{id:'',label:'Choose a model profile'},...preparation.model_profiles.map(row=>({id:row.id,label:row.title}))]);
  $('gegi-study-model-profile').value=preparation.model_profiles.some(row=>row.id===profile)?profile:'';
  options('gegi-study-preparation-calibration',[{id:'',label:'Choose an interaction calibration'},...preparation.calibrations.map(row=>({id:row.id,label:row.label}))]);
  $('gegi-study-preparation-calibration').value=preparation.calibrations.some(row=>row.id===calibration)?calibration:preparation.calibrations.length===1?preparation.calibrations[0].id:'';
  for(const [id,model,label]of [['gegi-study-mixture-cs','cs137_single_photon','Cs-137'],['gegi-study-mixture-co','co60_single_photon','Co-60']]){
    const selected=$(id).value,profiles=preparation.model_profiles.filter(row=>row.source_model===model&&row.status==='available');
    options(id,[{id:'',label:'Choose a registered '+label+' profile'},...profiles.map(row=>({id:row.id,label:row.title}))]);
    $(id).value=profiles.some(row=>row.id===selected)?selected:'';
  }
  showSourceStudyPreparationSelection();
}
function sourceStudyPreparationCandidate(acquisition,id){
  return acquisition.candidates.find(row=>row.original_trigger_id===id&&row.calibration_id===$('gegi-study-preparation-calibration').value);
}
function sourceStudyPreparationFitRecord(acquisition,id){
  const saved=sourceStudyPreparationCandidate(acquisition,id);
  return saved?{original_trigger_id:id,status:saved.status,fit_status:saved.fit_status,unsupported_reason:saved.unsupported_reason}:
    {original_trigger_id:id,availability:'No sealed matching interaction fit is listed for this calibration.'};
}
function showSourceStudyPreparationSelection(){
  const acquisition=selectedSourceStudyPreparationAcquisition(),profile=selectedSourceStudyProfile(),calibration=selectedSourceStudyPreparationCalibration();
  $('gegi-study-profile-description').textContent=profile?profile.title+' · '+sourceStudyText(profile.scope)+' Incident lines: '+profile.incident_lines_keV.join(', ')+' keV.':
    sourceStudyPreparation.model_profiles.length?'Choose a source model profile explicitly.':'Unavailable · no source model profile is available. Import physical model inputs below.';
  const candidates=$('gegi-study-preparation-candidates'),summary=$('gegi-study-preparation-summary'),status=$('gegi-study-preparation-status');
  candidates.replaceChildren();summary.replaceChildren();
  if(acquisition){
    candidates.append(node('p','Original candidate IDs: '+acquisition.original_trigger_ids.join(', ')+'.'));
    if(calibration){
      const table=node('table'),body=node('tbody');
      for(const id of acquisition.original_trigger_ids){
        const record=sourceStudyPreparationFitRecord(acquisition,id),row=node('tr'),label=node('th',String(id));label.scope='row';
        row.append(label,node('td',[record.status,record.fit_status,record.unsupported_reason,record.availability].filter(Boolean).map(sourceStudyText).join(' · ')));body.append(row);
      }
      table.append(body);candidates.append(table);
    }else candidates.append(node('p','Choose an interaction calibration to see its matching saved fit states.'));
  }
  try{
    const ids=sourceStudyPreparationIds();
    if(!acquisition)status.textContent=sourceStudyPreparation.acquisitions.length?'Choose a completed acquisition.':'Unavailable · no completed acquisition is available.';
    else if(!profile)status.textContent='Unavailable until a source model profile is selected.';
    else if(!calibration)status.textContent='Unavailable until a matching interaction calibration is selected.';
    else if(!ids.length)status.textContent='Enter original trigger IDs, or select all listed IDs. Unknown and unsupported IDs remain in the plan.';
    else{
      summary.append(sourceStudySection('Selected original IDs and saved states',{original_trigger_ids:ids,saved_fit_states:ids.map(id=>sourceStudyPreparationFitRecord(acquisition,id))}));
      const hasFitted=ids.some(id=>sourceStudyPreparationCandidate(acquisition,id)?.status==='fitted');
      status.textContent=(hasFitted?'':'Unavailable · no sealed fitted result is listed for these IDs; their unknown and unsupported states remain in the plan. ')+
        'Save preparation plan records this selection and configuration without starting calculation.';
    }
  }catch(error){status.textContent=error.message;}
  sourceStudyControls();
}
function sourceStudyPreparationRequest(){
  const acquisition=selectedSourceStudyPreparationAcquisition(),profile=selectedSourceStudyProfile(),calibration=selectedSourceStudyPreparationCalibration();
  if(!acquisition||!profile||!calibration)throw Error('Choose a completed acquisition, source model profile and matching interaction calibration.');
  const ids=sourceStudyPreparationIds();if(!ids.length)throw Error('Enter original trigger IDs.');
  const source_points=sourceStudySourcePoints();
  const seedText=$('gegi-study-seed-base').value.trim(),seed_base=Number(seedText);
  if(!/^\d+$/.test(seedText)||!Number.isSafeInteger(seed_base))throw Error('Enter a nonnegative seed base that can be represented exactly.');
  return {name:$('gegi-study-preparation-name').value.trim(),acquisition_name:acquisition.name,report_sha256:acquisition.report_sha256,
    calibration_id:calibration.id,model_profile_id:profile.id,original_trigger_ids:ids,source_points,
    samples_per_stratum:exactInteger($('gegi-study-samples-per-stratum').value.trim(),'Samples per stratum'),seed_base,
    noise_draws:exactInteger($('gegi-study-noise-draws').value.trim(),'Noise draws'),
    energy_refinement_steps:exactInteger($('gegi-study-energy-steps').value.trim(),'Energy refinement steps'),
    native_refinement_steps:exactInteger($('gegi-study-native-steps').value.trim(),'Native waveform refinement steps')};
}
async function prepareSourceStudy(){
  if(sourceStudyBusy)return;
  sourceStudyBusy=true;sourceStudyControls();
  try{
    const state=await api('/api/workflow/gegi-studies/prepare',sourceStudyPreparationRequest());
    ++sourceStudyGeneration;$('gegi-study-results').replaceChildren();
    $('gegi-study-list').value=state.archived===true?'archived':'active';
    await refreshSourceStudies();$('gegi-study-name').value=state.name;showSourceStudy(state);
    $('gegi-study-preparation-status').textContent='Saved preparation plan '+state.name+' · '+state.status.replaceAll('_',' ')+'. No calculation was started.';
    $('gegi-study-preparation-summary').append(sourceStudySection('Saved source positions',{source_points:state.config.source_points}));
  }catch(error){$('gegi-study-preparation-status').textContent=error.message;}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
async function importSourceStudyModel(){
  if(sourceStudyBusy)return;
  sourceStudyBusy=true;sourceStudyControls();
  try{
    const reply=await api('/api/workflow/gegi-studies/import-model',{bundle_ref:$('gegi-study-model-bundle').value.trim()});
    await refreshSourceStudies();$('gegi-study-model-profile').value=reply.profile_id;showSourceStudyPreparationSelection();
    $('gegi-study-import-model-status').textContent=reply.title+' · '+reply.status.replaceAll('_',' ')+
      ($('gegi-study-model-profile').value===reply.profile_id?'. Its profile is selected.':'. Refresh studies to load its profile.')+' No calculation was started.';
  }catch(error){$('gegi-study-import-model-status').textContent=error.message;}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
async function composeSourceStudyModel(){
  if(sourceStudyBusy)return;
  sourceStudyBusy=true;sourceStudyControls();
  try{
    const photon_weights=['gegi-study-mixture-weight-cs','gegi-study-mixture-weight-co1','gegi-study-mixture-weight-co2'].map(id=>{
      const text=$(id).value.trim(),value=Number(text);
      if(!text||!Number.isFinite(value)||value<=0)throw Error('Enter each relative emitted-photon weight explicitly as a positive number.');
      return value;
    });
    const reply=await api('/api/workflow/gegi-studies/compose-model',{name:$('gegi-study-mixture-name').value.trim(),
      cs_profile_id:$('gegi-study-mixture-cs').value,co_profile_id:$('gegi-study-mixture-co').value,photon_weights});
    await refreshSourceStudies();$('gegi-study-model-profile').value=reply.profile_id;showSourceStudyPreparationSelection();
    $('gegi-study-compose-model-status').textContent='Created '+reply.title+'. Normalized emitted-photon weights: '+
      reply.incident_lines_keV.map((energy,index)=>energy+' keV = '+reply.line_masses[index]).join('; ')+
      '. Its profile is selected. No calculation was started.';
  }catch(error){$('gegi-study-compose-model-status').textContent=error.message;}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
function showSourceStudyConfiguration(configuration){
  sourceStudyConfiguration=configuration;
  const prior=$('gegi-study-configuration-acquisition').value;
  options('gegi-study-configuration-acquisition',[{id:'',label:'Choose an acquisition'},...configuration.acquisitions.map(row=>({id:row.name,label:row.label}))]);
  const current=configuration.acquisitions.find(row=>row.name===candidateJob?.name&&row.report_sha256===candidateJob?.report_sha256);
  $('gegi-study-configuration-acquisition').value=configuration.acquisitions.some(row=>row.name===prior)?prior:current?.name||configuration.acquisitions[0]?.name||'';
  sourceStudyPreparedInputs();
}
function sourceStudyPreparedInputs(){
  const acquisition=selectedSourceStudyAcquisition(),prior=$('gegi-study-prepared-input').value;
  const matched=sourceStudyConfiguration.prepared_inputs.filter(row=>acquisition&&row.acquisition_names.includes(acquisition.name)&&row.report_sha256===acquisition.report_sha256);
  options('gegi-study-prepared-input',[{id:'',label:'Choose a prepared input'},...matched.map(row=>({id:row.id,label:row.label,available:row.status==='available',reason:row.reason||'Unavailable'}))]);
  $('gegi-study-prepared-input').value=matched.some(row=>row.id===prior&&row.status==='available')?prior:matched.find(row=>row.status==='available')?.id||'';
  showSourceStudyPreparedInput();
}
function showSourceStudyPreparedInput(){
  const acquisition=selectedSourceStudyAcquisition(),prepared=selectedSourceStudyPrepared(),target=$('gegi-study-prepared-summary');target.replaceChildren();
  if(!acquisition)$('gegi-study-configuration-status').textContent=sourceStudyConfiguration.acquisitions.length?'Choose a completed acquisition.':'No completed acquisition is available.';
  else if(!prepared){
    const reasons=sourceStudyConfiguration.prepared_inputs.filter(row=>row.acquisition_names.includes(acquisition.name)&&row.report_sha256===acquisition.report_sha256&&row.reason).map(row=>row.reason);
    $('gegi-study-configuration-status').textContent='No available prepared input matches this acquisition. Study configuration is unavailable.'+(reasons.length?' '+reasons.join(' '):'');
  }else{
    $('gegi-study-configuration-status').textContent='This input selects its entire original ID group. Saving creates a study configuration without starting calculation.';
    target.append(sourceStudySection('Prepared input · read only',{original_trigger_ids:prepared.original_trigger_ids,
      source_model:prepared.source_model,source_points:prepared.source_points,stages:prepared.stages}));
  }
  sourceStudyControls();
}
async function configureSourceStudy(){
  const acquisition=selectedSourceStudyAcquisition(),prepared=selectedSourceStudyPrepared();
  if(sourceStudyBusy||!acquisition||prepared?.status!=='available')return;
  sourceStudyBusy=true;sourceStudyControls();
  try{
    const state=await api('/api/workflow/gegi-studies/configure',{name:$('gegi-study-configuration-name').value.trim(),
      acquisition_name:acquisition.name,report_sha256:acquisition.report_sha256,prepared_id:prepared.id});
    ++sourceStudyGeneration;$('gegi-study-results').replaceChildren();
    $('gegi-study-list').value=state.archived===true?'archived':'active';
    await refreshSourceStudies();$('gegi-study-name').value=state.name;showSourceStudy(state);
    $('gegi-study-configuration-status').textContent='Saved study '+state.name+'. No calculation was started.';
    if(state.status==='completed'){sourceStudyBusy=false;await openSourceStudyResults();}
  }catch(error){$('gegi-study-configuration-status').textContent=error.message;}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
function showSourceStudy(state){
  sourceStudy=state;
  const parentSources=$('gegi-study-parent-source-components');
  if(parentSources.dataset.study!==state.name){
    parentSources.dataset.study=state.name;parentSources.replaceChildren();sourceStudyParentSources=[];
    $('gegi-study-parent-source-status').textContent='Load registered complete-parent source inputs for '+state.name+'. Select distinct original physical libraries and enter initial-parent priors explicitly.';
  }
  const backgroundCases=$('gegi-study-background-cases');
  if(backgroundCases.dataset.study!==state.name){
    backgroundCases.dataset.study=state.name;backgroundCases.replaceChildren();sourceStudyBackgroundCases=[];
    $('gegi-study-background-status').textContent='Load registered saved cases for '+state.name+'. Select cases and their prior weights explicitly; compatibility is checked by the saved-case calculation.';
  }
  const fractionFirst=$('gegi-study-fraction-first');
  if(fractionFirst.dataset.study!==state.name){
    fractionFirst.dataset.study=state.name;
    const components=(state.config.source_points||[]).map(point=>({id:String(point.id),label:String(point.id)+' · ['+point.source_mm.join(', ')+'] mm'}));
    options('gegi-study-fraction-first',[{id:'',label:'Choose the first component'},...components]);
    options('gegi-study-fraction-second',[{id:'',label:'Choose the second component'},...components]);
    $('gegi-study-fraction-status').textContent='Use this saved analysis\'s full original-ID group. Choose two distinct components in a fixed order and enter the f grid explicitly.';
  }
  const independentModel=$('gegi-study-independent-model');
  if(independentModel.dataset.study!==state.name){
    independentModel.dataset.study=state.name;independentModel.value='';
    $('gegi-study-independent-status').textContent='Choose the isolated independent single-photon model explicitly for this saved spatial mixture. Shared ADC samples, pileup and missing factors remain visible.';
  }
  const weights=$('gegi-study-spatial-mixture-weights');
  if(weights.dataset.study!==state.name){
    weights.dataset.study=state.name;weights.replaceChildren();
    for(const point of state.config.source_points||[]){
      const label=node('label',String(point.id)+' · ['+point.source_mm.join(', ')+'] mm · relative photon weight'),input=node('input');
      input.type='number';input.step='any';input.inputMode='decimal';input.autocomplete='off';
      input.placeholder='Enter a positive weight';input.dataset.sourceId=String(point.id);input.oninput=sourceStudyControls;
      label.append(input);weights.append(label);
    }
    $('gegi-study-spatial-mixture-status').textContent='Using saved source study '+state.name+'. Enter every declared source weight explicitly; missing original-ID evidence remains unknown.';
  }
  sourceStudyStatus('Study '+state.name+(state.archived===true?' · archived':'')+' · task '+state.status.replaceAll('_',' ')+
    (state.status==='completed'?'. Scientific status is shown separately in saved results.':'.')+(state.error?' '+state.error:''),!!state.error);
  const target=$('gegi-study-stages');target.replaceChildren();
  for(const stage of state.stages)target.append(node('p',stage.key+' · '+stage.kind.replaceAll('_',' ')+' · '+stage.status.replaceAll('_',' ')+
    (stage.scientific_status?' · scientific status '+stage.scientific_status.replaceAll('_',' '):'')+(stage.error||stage.unsupported_reason?' · '+(stage.error||stage.unsupported_reason):'')));
  const option=Array.from($('gegi-study-name').children).find(row=>row.value===state.name);
  if(option)option.textContent=state.name+' · '+state.status.replaceAll('_',' ');
  sourceStudyControls();
}
async function inspectSourceStudy(name){
  const generation=sourceStudyGeneration;
  try{const state=await api('/api/workflow/gegi-studies/state?'+new URLSearchParams({name}));
    if(generation===sourceStudyGeneration&&$('gegi-study-name').value===name)showSourceStudy(state);
  }catch(error){if(generation===sourceStudyGeneration)sourceStudyStatus(error.message,true);}
}
async function registerSourceStudy(holdout=false){
  sourceStudyBusy=true;sourceStudyControls();
  try{
    const name=$('gegi-study-register-name').value.trim(),ref=$('gegi-study-manifest').value.trim();
    const state=holdout?await api('/api/workflow/gegi-studies/source-holdout',{name,declaration_ref:ref}):
      await api('/api/workflow/gegi-studies/register',{name,manifest_ref:ref});
    ++sourceStudyGeneration;$('gegi-study-results').replaceChildren();
    $('gegi-study-list').value=state.archived===true?'archived':'active';
    await refreshSourceStudies();$('gegi-study-name').value=state.name;showSourceStudy(state);
    if(holdout&&state.status==='completed'){sourceStudyBusy=false;await openSourceStudyResults();}
  }catch(error){sourceStudyStatus(error.message,true);}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
async function manageSourceStudy(action){
  if(!sourceStudy||sourceStudyBusy)return;
  const name=sourceStudy.name,generation=sourceStudyGeneration;
  sourceStudyBusy=true;sourceStudyControls();
  try{const state=await api('/api/workflow/gegi-studies/'+action,{name});
    if(generation===sourceStudyGeneration&&$('gegi-study-name').value===name){
      if(action==='archive'||action==='restore'){
        sourceStudyEntries=sourceStudyEntries.map(row=>row.name===name?{...row,archived:state.archived===true,status:state.status}:row);
        $('gegi-study-list').value=state.archived===true?'archived':'active';renderSourceStudyList();$('gegi-study-name').value=name;
      }
      showSourceStudy(state);
    }
  }catch(error){if(generation===sourceStudyGeneration)sourceStudyStatus(error.message,true);}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
async function mixSavedSourceStudy(){
  if(!sourceStudy||sourceStudyBusy)return;
  const original=sourceStudy.name;sourceStudyBusy=true;sourceStudyControls();
  try{
    const photon_weights=Array.from($('gegi-study-spatial-mixture-weights').querySelectorAll('input')).map(input=>{
      const text=input.value.trim(),photon_weight=Number(text);
      if(!text||!Number.isFinite(photon_weight)||photon_weight<=0)throw Error('Enter a positive relative emitted-photon weight for every declared source point.');
      return {source_id:input.dataset.sourceId,photon_weight};
    });
    const state=await api('/api/workflow/gegi-studies/mix-saved',{name:$('gegi-study-spatial-mixture-name').value.trim(),source_study:original,photon_weights});
    ++sourceStudyGeneration;$('gegi-study-results').replaceChildren();$('gegi-study-list').value='active';
    await refreshSourceStudies();$('gegi-study-name').value=state.name;showSourceStudy(state);
    $('gegi-study-spatial-mixture-status').textContent='Saved mixture analysis '+state.name+' from '+original+'. All selected original IDs are retained. No scientific stage was rerun.';
    sourceStudyBusy=false;await openSourceStudyResults();
  }catch(error){$('gegi-study-spatial-mixture-status').textContent=error.message;}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
async function independentSavedSourceStudy(){
  if(!sourceStudy||sourceStudyBusy)return;
  const original=sourceStudy.name;sourceStudyBusy=true;sourceStudyControls();
  try{
    const state=await api('/api/workflow/gegi-studies/independent-saved',{
      name:$('gegi-study-independent-name').value.trim(),source_study:original,model_kind:$('gegi-study-independent-model').value});
    ++sourceStudyGeneration;$('gegi-study-results').replaceChildren();$('gegi-study-list').value='active';
    await refreshSourceStudies();$('gegi-study-name').value=state.name;showSourceStudy(state);
    $('gegi-study-independent-status').textContent='Saved conditional event analysis '+state.name+' from '+original+'. The complete original-ID group is retained; no scientific worker was started.';
    sourceStudyBusy=false;await openSourceStudyResults();
  }catch(error){$('gegi-study-independent-status').textContent=error.message;}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
function sourceStudyFractionGrid(){
  const text=$('gegi-study-fraction-grid').value.trim();
  if(!text)throw Error('Enter the photon-fraction grid explicitly, including exact 0 and 1.');
  const tokens=text.split(/[\s,]+/);
  if(tokens.some(value=>!value))throw Error('Enter every grid value explicitly, without an empty value.');
  const grid=tokens.map(value=>Number(value));
  if(grid.some(value=>!Number.isFinite(value)||value<0||value>1)||grid.some((value,index)=>index>0&&value<=grid[index-1])||grid[0]!==0||grid[grid.length-1]!==1)
    throw Error('Use strictly increasing finite f values in [0,1], starting with exact 0 and ending with exact 1.');
  return grid;
}
async function profileSourceStudyFractions(){
  if(!sourceStudy||sourceStudyBusy)return;
  const original=sourceStudy.name;sourceStudyBusy=true;sourceStudyControls();
  try{
    const state=await api('/api/workflow/gegi-studies/fraction-profile',{
      name:$('gegi-study-fraction-name').value.trim(),source_study:original,
      component_ids:[$('gegi-study-fraction-first').value,$('gegi-study-fraction-second').value],fractions:sourceStudyFractionGrid()});
    ++sourceStudyGeneration;$('gegi-study-results').replaceChildren();$('gegi-study-list').value='active';
    await refreshSourceStudies();$('gegi-study-name').value=state.name;showSourceStudy(state);
    $('gegi-study-fraction-status').textContent='Saved finite photon-fraction grid '+state.name+' from '+original+'. The full selected group and modeled subset remain separate; no scientific worker was started.';
    sourceStudyBusy=false;await openSourceStudyResults();
  }catch(error){$('gegi-study-fraction-status').textContent=error.message;}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
async function loadSourceStudyBackgroundCases(){
  if(!sourceStudy||sourceStudyBusy)return;
  const original=sourceStudy.name;sourceStudyBusy=true;sourceStudyControls();
  try{
    const reply=await api('/api/workflow/gegi-studies/background-case-options?'+new URLSearchParams({name:original}));
    sourceStudyBackgroundCases=reply.cases;const target=$('gegi-study-background-cases');target.replaceChildren();
    const table=node('table'),head=node('thead'),labels=node('tr'),body=node('tbody');
    for(const text of ['Use','Original ID','Source ID · position mm','Saved case','Binding','Prior weight · before pre codes']){const cell=node('th',text);cell.scope='col';labels.append(cell);}
    head.append(labels);table.append(head,body);
    for(const item of sourceStudyBackgroundCases){
      const row=node('tr');row.dataset.backgroundCase=item.id;
      const select=node('td'),checkbox=node('input');checkbox.type='checkbox';checkbox.dataset.backgroundSelected='';
      checkbox.setAttribute('aria-label','Use original '+item.original_trigger_id+' case '+item.id);checkbox.onchange=sourceStudyControls;select.append(checkbox);
      const binding=node('td');binding.append(node('code',item.result.ref),node('p','SHA256 '+item.result.sha256,'muted'));
      const prior=node('td'),input=node('input');input.type='number';input.step='any';input.inputMode='decimal';input.autocomplete='off';input.placeholder='Enter positive prior';input.dataset.backgroundPrior='';input.oninput=sourceStudyControls;
      input.setAttribute('aria-label','Prior weight before pre codes for original '+item.original_trigger_id+' case '+item.id);prior.append(input);
      row.append(select,node('td',String(item.original_trigger_id)),node('td',item.source_ids.join(', ')+' · ['+item.source_mm.join(', ')+']'),
        node('td',(item.input_kind==='known_history_pair'?'Known native history':'Zero external current · residual two-pole state')+' · '+item.study_names.join(', ')),binding,prior);body.append(row);
    }
    target.append(table);$('gegi-study-background-status').textContent=reply.cases.length+
      ' explicitly bound saved cases. Select at least two for the same original observation and source law, and enter each pre-evidence prior weight. All '+reply.selected_original_trigger_ids.join(', ')+' selected original IDs remain in the analysis.';
  }catch(error){$('gegi-study-background-status').textContent=error.message;}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
async function saveSourceStudyBackgroundMixture(){
  if(!sourceStudy||sourceStudyBusy)return;
  const original=sourceStudy.name;sourceStudyBusy=true;sourceStudyControls();
  try{
    const cases=Array.from($('gegi-study-background-cases').querySelectorAll('[data-background-case]'))
      .filter(row=>row.querySelector('[data-background-selected]').checked).map(row=>{
        const text=row.querySelector('[data-background-prior]').value.trim(),prior_weight=Number(text);
        if(!text||!Number.isFinite(prior_weight)||prior_weight<=0)throw Error('Enter each selected case\'s positive prior weight before the pre-signal evidence.');
        return {case_id:row.dataset.backgroundCase,prior_weight};
      });
    if(cases.length<2)throw Error('Select at least two saved background cases explicitly.');
    const state=await api('/api/workflow/gegi-studies/background-mixture',{
      name:$('gegi-study-background-name').value.trim(),source_study:original,cases});
    ++sourceStudyGeneration;$('gegi-study-results').replaceChildren();$('gegi-study-list').value='active';
    await refreshSourceStudies();$('gegi-study-name').value=state.name;showSourceStudy(state);
    $('gegi-study-background-status').textContent='Saved '+state.name+'. The full original-ID group is retained; this calculation used only the selected saved case evidence.';
    sourceStudyBusy=false;await openSourceStudyResults();
  }catch(error){$('gegi-study-background-status').textContent=error.message;}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
async function loadSourceStudyParentSources(){
  if(!sourceStudy||sourceStudyBusy)return;
  const original=sourceStudy.name;sourceStudyBusy=true;sourceStudyControls();
  try{
    const reply=await api('/api/workflow/gegi-studies/parent-source-options?'+new URLSearchParams({name:original}));
    sourceStudyParentSources=reply.components;const target=$('gegi-study-parent-source-components');target.replaceChildren();
    const table=node('table'),head=node('thead'),labels=node('tr'),body=node('tbody');
    for(const text of ['Use','Registered study / library','Original source / position mm','Saved original-ID results','Initial-parent prior weight']){const cell=node('th',text);cell.scope='col';labels.append(cell);}
    head.append(labels);table.append(head,body);
    for(const item of reply.components){
      const row=node('tr');row.dataset.parentSource=item.id;row.dataset.parentLibrary=item.physical_library_sha256;
      const choose=node('td'),check=node('input');check.type='checkbox';check.dataset.parentSourceSelected='';check.onchange=sourceStudyControls;
      check.setAttribute('aria-label','Use '+item.study_name+' source '+item.library_id);choose.append(check);
      const study=node('td',item.study_name+' · '+item.library_id+' · '+item.initial_parent_count+' initial parents · seed '+item.seed);
      const identity=node('details');identity.append(node('summary','Source binding and fixed onset'),node('code',item.library.ref),node('p','SHA256 '+item.library.sha256),node('pre',sourceStudyText(item.onset_measure)));study.append(identity);
      const results=node('td');for(const tid of reply.selected_original_trigger_ids)results.append(node('p',tid+' · '+(item.results[String(tid)]?sourceStudyText(item.scientific_statuses[String(tid)]):'Missing saved component result')));
      const prior=node('td'),input=node('input');input.type='number';input.step='any';input.inputMode='decimal';input.autocomplete='off';input.placeholder='Enter positive parent prior';input.dataset.parentSourceWeight='';input.oninput=sourceStudyControls;input.setAttribute('aria-label','Initial-parent prior for '+item.library_id);prior.append(input);
      row.append(choose,study,node('td',item.source_id+' · ['+item.source_mm.join(', ')+']'),results,prior);body.append(row);
    }
    target.append(table);
    $('gegi-study-parent-source-status').textContent=reply.distinct_physical_library_count+' distinct original forward parent '+
      (reply.distinct_physical_library_count===1?'library':'libraries')+' available across '+reply.components.length+' registered components. '+
      (reply.distinct_physical_library_count<2?'Saving a multi-source mixture requires a second real independent library; copies or another registration of the same library do not qualify.':'Choose at least two distinct physical libraries and enter every parent prior explicitly.')+
      ' Full original IDs remain '+reply.selected_original_trigger_ids.join(', ')+'. No calculation was started.';
  }catch(error){$('gegi-study-parent-source-status').textContent=error.message;}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
async function saveSourceStudyParentMixture(){
  if(!sourceStudy||sourceStudyBusy)return;
  const original=sourceStudy.name;sourceStudyBusy=true;sourceStudyControls();
  try{
    const selected=Array.from($('gegi-study-parent-source-components').querySelectorAll('[data-parent-source]')).filter(row=>row.querySelector('[data-parent-source-selected]').checked);
    if(selected.length<2||new Set(selected.map(row=>row.dataset.parentLibrary)).size!==selected.length)throw Error('Choose at least two distinct original physical libraries, not copies or registrations of one source.');
    const components=selected.map(row=>{const text=row.querySelector('[data-parent-source-weight]').value.trim(),initial_parent_weight=Number(text);if(!text||!Number.isFinite(initial_parent_weight)||initial_parent_weight<=0)throw Error('Enter each selected source\'s positive initial-parent prior before pre-code evidence.');return {component_id:row.dataset.parentSource,initial_parent_weight};});
    const state=await api('/api/workflow/gegi-studies/parent-source-mixture',{name:$('gegi-study-parent-source-name').value.trim(),source_study:original,components});
    ++sourceStudyGeneration;$('gegi-study-results').replaceChildren();$('gegi-study-list').value='active';
    await refreshSourceStudies();$('gegi-study-name').value=state.name;showSourceStudy(state);
    $('gegi-study-parent-source-status').textContent='Saved '+state.name+' using only the explicitly selected complete-parent source results. No native response, noise or score was rerun.';
    sourceStudyBusy=false;await openSourceStudyResults();
  }catch(error){$('gegi-study-parent-source-status').textContent=error.message;}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
function sourceStudyText(value){return value===null||value===undefined?'Unavailable':typeof value==='object'?JSON.stringify(value,null,2):String(value).replaceAll('_',' ');}
function sourceStudyDetails(title,build){
  const details=node('details');details.append(node('summary',title));
  details.ontoggle=()=>{
    if(!details.open)return;
    build(details);details.ontoggle=null;
  };
  return details;
}
function sourceStudySection(title,fields){
  const section=node('section');section.append(node('h4',title));
  if(!fields){section.append(node('p','Unsupported · no saved evidence.'));return section;}
  if(typeof fields!=='object'){section.append(node('p',sourceStudyText(fields)));return section;}
  if(Array.isArray(fields)){
    if(!fields.length)section.append(node('p','Unsupported · no saved evidence.'));
    for(const [index,value]of fields.entries())section.append(sourceStudySection(value.title||'Saved evidence '+(index+1),value));
    return section;
  }
  const table=node('table'),body=node('tbody');
  for(const [key,value]of Object.entries(fields)){
    const row=node('tr'),label=node('th',key.replaceAll('_',' ')),cell=node('td');label.scope='row';
    cell.append(node(typeof value==='object'&&value!==null?'pre':'span',sourceStudyText(value)));row.append(label,cell);body.append(row);
  }
  table.append(body);section.append(table);return section;
}
function sourceStudyPopulationPositionAction(original){
  const fields=node('fieldset'),load=node('button','Load registered positions'),body=node('div'),status=node('p','','muted');
  fields.id='gegi-study-population-position';load.type='button';status.setAttribute('role','status');
  fields.append(node('legend','Source position and activity on the shared readout'),
    node('p','Choose a source and any isotopes sharing its location. Other source locations and the observed samples stay fixed.','muted'),
    load,body,status);
  const select=(hint,options)=>{
    const input=node('select');
    for(const entry of [{title:hint,key:''},...options]){
      const option=node('option',entry.title);option.value=entry.key;input.append(option);
    }
    return input;
  };
  const label=(title,control)=>{const l=node('label',title+' ');l.append(control);return l;};
  const probability=()=>{const input=node('input');input.type='number';input.min='0';input.max='1';input.step='any';return input;};
  const render=catalog=>{
    const group=new Map(catalog.choices.map(c=>[c.observation,c.title]));
    const obs=select('Choose an observation',Array.from(group,([key,title])=>({key,title:title+' · '+key.slice(0,12)})));
    if(group.size===1)obs.selectedIndex=1;
    const family=select('Choose a source',catalog.families.map(id=>({key:id,title:id})));
    const companions=node('div'),editor=node('div');
    body.replaceChildren(label('Original observation',obs),label('Designated source',family),companions,editor);
    if(catalog.unavailable.length)body.append(sourceStudySection('Studies that could not be opened',catalog.unavailable));
    const shared=new Map();
    const edit=event=>{
      const knownKey=event?.target?.id==='gegi-study-known-location'?event.target.value:'';
      editor.replaceChildren();status.textContent='';
      if(!family.value||!obs.value)return;
      const together=Array.from(shared.values()).filter(r=>r.input.checked).map(r=>r.source);
      const positions=new Map();
      for(const c of catalog.choices){
        if(c.observation!==obs.value)continue;
        const point=c.points.find(p=>p.id===family.value);if(!point)continue;
        const key=JSON.stringify(point.source_mm);
        if(together.length&&(!c.nuclei[family.value]||!together.every(s=>c.nuclei[s.family_id]===s.source_id&&
          c.points.some(p=>p.id===s.family_id&&JSON.stringify(p.source_mm)===key))))continue;
        if(!positions.has(key))positions.set(key,{xyz:point.source_mm,options:[]});
        const adjustable=c.rate_support&&[...c.rate_support[0].source_activities_Bq,
          ...(c.fixed_photon_prior?[]:c.rate_support[0].photon_rates)].some(s=>s.source_id!==family.value&&
            !together.some(t=>t.family_id===s.source_id));
        if(knownKey===key||adjustable||c.rate_support?.length!==1)positions.get(key).options.push(c);
      }
      if(!positions.size){status.textContent='No registered result for the selected sources together on this observation.';return;}
      const known=positions.has(knownKey);
      const location=select('Compare possible positions',Array.from(positions,([key,p])=>({
        key,title:'Known location · '+p.xyz.join(', ')+' mm'
      })));
      location.id='gegi-study-known-location';location.onchange=edit;
      location.value=known?knownKey:'';
      editor.append(label('Position model',location));
      const admission=select('Admission unavailable',catalog.admissions.filter(c=>c.observation===obs.value));
      const coupling=select('Choose the numerical design',[
        {key:'disjoint',title:'Disjoint numerical streams across positions'},
        {key:'paired_by_population',title:'Same population and noise seeds across positions within each run'}
      ]);
      const prior=node('input'),level=probability(),name=node('input'),save=node('button','Save position comparison');
      const libraries=node('input');libraries.type='checkbox';
      const coincidences=node('input');coincidences.type='checkbox';
      const timing=node('input');timing.type='checkbox';
      name.maxLength=48;save.type='button';prior.type='checkbox';
      if(known)save.textContent='Save known-location study';
      const table=node('table'),head=node('thead'),header=node('tr'),rows=node('tbody'),controls=[];
      for(const title of [known?'Location ID':'Hypothesis','World XYZ (mm)','Primary','Independent check',...(known?[]:['Prior mass'])]){
        const th=node('th',title);th.scope='col';header.append(th);
      }
      head.append(header);table.append(head,rows);
      for(const [key,site] of positions){
        if(known&&key!==knownKey)continue;
        const {xyz,options}=site;
        const tr=node('tr'),id=node('input'),primary=select('Missing',options),check=select('Missing',options),mass=probability();
        id.value='position-'+String(controls.length+1);id.setAttribute('aria-label','Hypothesis at '+xyz.join(', '));
        for(const input of [id,node('span',xyz.join(', ')),primary,check,...(known?[]:[mass])]){
          const cell=node('td');cell.append(input);tr.append(cell);
        }
        rows.append(tr);controls.push({id,xyz,primary,check,mass});
      }
      const complete=controls.length>1&&controls.every(c=>c.primary.options.length>2)&&admission.options.length>1;
      const rateForm=node('div'),byKey=new Map(catalog.choices.map(c=>[c.key,c]));
      let rateKey='',rateInputs=[];
      const validRates=chosen=>{
        const choices=chosen.flatMap(c=>[c.primary,c.independent_check]).filter(Boolean).map(k=>byKey.get(k));
        const support=choices.find(c=>c.rate_support)?.rate_support;
        const savedKey=support?JSON.stringify(support):'';
        const fixedPhotons=choices.some(c=>c.fixed_photon_prior);
        const key=savedKey+(support&&fixedPhotons?'_fixed_photons':'');
        const consistent=!support||choices.every(c=>JSON.stringify(c.rate_support)===savedKey);
        if((consistent?key:'incompatible')!==rateKey){
          rateKey=consistent?key:'incompatible';rateInputs=[];rateForm.replaceChildren();
          if(!consistent){
            rateForm.append(node('p','Select the same full rate grid in every available lane to integrate source strength.'));
          }else if(support){
            rateForm.append(node('h5','Shared rate uncertainty'),
              node('p','Enter the prior mass of every rate vector before selecting the anchors. Use the same law at every position. The masses must sum to one.','muted'));
            for(const r of support){
              const mass=probability();
              const units=[...r.source_activities_Bq.map(s=>s.source_id+' '+s.activity_Bq+' Bq'),
                ...r.photon_rates.map(s=>s.source_id+' '+s.energy_keV+' keV · '+s.emitted_photons_per_second+' photons/s')];
              rateForm.append(label(r.id+' · '+units.join(', ')+' · mass',mass));
              rateInputs.push({id:r.id,mass});
            }
            const optional=[...support[0].source_activities_Bq,...(fixedPhotons?[]:support[0].photon_rates)].filter(s=>known||
              (s.source_id!==family.value&&!together.some(t=>t.family_id===s.source_id)));
            if(optional.length){
              const add=node('button','Add a zero-rate alternative'),extras=node('div');
              add.type='button';
              rateForm.append(add,extras);
              add.onclick=()=>{
                const row=node('fieldset'),id=node('input'),mass=probability(),remove=node('button','Remove');
                const base=select('Choose a saved rate vector',support.map(r=>({key:r.id,title:r.id})));
                remove.type='button';
                row.append(node('legend','Set selected rates to zero'),
                  label('New rate ID',id),label('Keep all other rates from',base));
                const parents=optional.map(s=>{
                  const box=node('input');box.type='checkbox';
                  row.append(label(s.source_id+(s.energy_keV==null?' · 0 Bq':' · '+s.energy_keV+' keV · 0 photons/s'),box));
                  return {key:s.source_id,box};
                });
                const alternative={get id(){return id.value.trim();},mass,base,
                  inactive:()=>parents.filter(r=>r.box.checked).map(r=>r.key)};
                rateInputs.push(alternative);
                row.append(label('Prior mass',mass),remove,node('p',
                  'Linked initial daughter inventories follow the parent. Keep the full external-rate prior for every alternative.','muted'));
                remove.onclick=()=>{rateInputs=rateInputs.filter(r=>r!==alternative);row.remove();update();};
                extras.append(row);update();
              };
            }
          }
        }
        return consistent&&(!support||(rateInputs.length>=2&&new Set(rateInputs.map(r=>r.id)).size===rateInputs.length&&
          rateInputs.every(r=>r.id&&(!r.base||(r.base.value&&r.inactive().length))&&r.mass.valueAsNumber>0&&r.mass.valueAsNumber<=1)&&
          Math.abs(rateInputs.reduce((sum,r)=>sum+r.mass.valueAsNumber,0)-1)<=1e-14));
      };
      const missing=node('div'),addMissing=node('button','Record an unavailable position');addMissing.type='button';
      const read=()=>[...controls.map(c=>({id:c.id.value.trim(),source_mm:c.xyz,primary:c.primary.value||null,independent_check:c.check.value||null})),
        ...Array.from(missing.children,row=>{
          const [id,...xyz]=row.querySelectorAll('input');
          return {id:id.value.trim(),source_mm:xyz.map(input=>input.valueAsNumber),primary:null,independent_check:null};
        })];
      const update=()=>{
        const chosen=read(),ratesReady=validRates(chosen);
        prior.disabled=!complete||missing.childElementCount>0;
        if(prior.disabled)prior.checked=false;
        level.disabled=known?rateInputs.length===0:!prior.checked;
        for(const c of controls)c.mass.disabled=!prior.checked;
        const total=controls.reduce((sum,c)=>sum+c.mass.valueAsNumber,0);
        const knownReady=rateInputs.length?level.valueAsNumber>0&&level.valueAsNumber<=1:coincidences.checked||timing.checked;
        save.disabled=!ratesReady||!name.value.trim()||name.value.trim()===original||!chosen.some(c=>c.primary)||
          (known?!knownReady:!coupling.value)||
          chosen.some(c=>!c.id||!c.source_mm.every(Number.isFinite)||(c.independent_check&&c.independent_check===c.primary))||
          new Set(chosen.map(c=>JSON.stringify(c.source_mm))).size!==chosen.length||
          new Set(chosen.map(c=>c.id)).size!==chosen.length||
          (prior.checked&&(!admission.value||chosen.some(c=>!c.primary||!c.independent_check)||
            ![level,...controls.map(c=>c.mass)].every(c=>c.valueAsNumber>0&&c.valueAsNumber<=1)||Math.abs(total-1)>1e-14));
      };
      addMissing.onclick=()=>{
        const row=node('div'),id=node('input'),remove=node('button','Remove');remove.type='button';
        row.append(label('Missing hypothesis',id));
        for(const axis of ['X','Y','Z']){
          const input=node('input');input.type='number';input.step='any';row.append(label(axis+' (mm)',input));
        }
        remove.onclick=()=>{row.remove();update();};row.append(remove);missing.append(row);update();
      };
      editor.append(node('p',known?
        'Use a coordinate known independently of the signal. Choose the full rate grid for rate estimates, or a fixed model with deposits or drift times below. Both need anchor admission and two independent integrations.':
        'Each row is one registered physical position. Missing results stay in the comparison. Different rate settings on the same populations cannot serve as independent checks.','muted'),
        table,...(known?[]:[missing,addMissing]),rateForm,...(known?[]:[label('Numerical streams across positions',coupling)]),label('Saved joint anchor admission',admission),
        label('Estimate library sampling error. Each library contains independent, equally weighted histories and distinct libraries are independent.',libraries),
        label('Show coincident energy deposits in the saved parent histories for each original window.',coincidences),
        label('Show overlapping drift times and residual signals at original trigger samples from saved responses.',timing),
        ...(known?[]:[label('These are all possible positions. The prior conditions on joint anchor selection. All pre-trigger samples enter the observation.',prior)]),
        label('Requested credible probability',level),label('New study name',name),save);
      if(!complete&&!known)editor.append(node('p','Position estimation requires multiple positions, separate integrations at each and an observed-anchor admission.','muted'));
      editor.oninput=update;update();
      save.onclick=async()=>{
        if(save.disabled||sourceStudyBusy||fields.disabled||sourceStudy?.name!==original)return;
        const slots=read();
        const request={name:name.value.trim(),source_study:original,family_id:family.value,positions:slots,numerical_coupling:known?'disjoint':coupling.value,
          anchor_admission:admission.value||null,conditioned_prior:prior.checked?{
            kind:'exhaustive_positions_given_joint_anchor_selection',credible_mass:level.valueAsNumber,
            points:slots.map((p,i)=>({id:p.id,source_mm:p.source_mm,mass:controls[i].mass.valueAsNumber}))}:null};
        if(known){
          request.known_position={position_id:slots[0].id};
          if(rateInputs.length)request.known_position.credible_mass=level.valueAsNumber;
        }
        if(together.length)request.co_located_sources=together;
        if(rateInputs.length)request.joint_rate_masses=rateInputs.map(r=>({id:r.id,mass:r.mass.valueAsNumber,
          ...(r.base?{base_rate_id:r.base.value,inactive_sources:r.inactive()}:{})}));
        if(libraries.checked)request.library_sampling_law='independent_uniform_complete_mark_libraries';
        if(coincidences.checked)request.deposit_coincidences=true;
        if(timing.checked)request.readout_timing=true;
        sourceStudyBusy=true;sourceStudyControls();status.textContent='Binding original positions, families, clocks and numerical evidence…';
        try{
          const state=await api('/api/workflow/gegi-studies/population-position',request);
          ++sourceStudyGeneration;$('gegi-study-results').replaceChildren();$('gegi-study-list').value='active';
          await refreshSourceStudies();$('gegi-study-name').value=state.name;showSourceStudy(state);
          sourceStudyBusy=false;await openSourceStudyResults();
        }catch(error){status.textContent=error.message;sourceStudyStatus(error.message,true);}
        finally{sourceStudyBusy=false;sourceStudyControls();}
      };
    };
    family.onchange=obs.onchange=()=>{
      shared.clear();companions.replaceChildren();
      for(const c of catalog.choices){
        if(c.observation!==obs.value||!c.nuclei[family.value])continue;
        const xyz=c.points.find(p=>p.id===family.value)?.source_mm;
        if(!xyz)continue;
        for(const p of c.points){
          if(!catalog.families.includes(p.id)||p.id===family.value||!c.nuclei[p.id]||
            JSON.stringify(p.source_mm)!==JSON.stringify(xyz))continue;
          const key=JSON.stringify([p.id,c.nuclei[p.id]]);
          if(shared.has(key))continue;
          const input=node('input');input.type='checkbox';input.onchange=edit;
          shared.set(key,{input,source:{family_id:p.id,source_id:c.nuclei[p.id]}});
          companions.append(label('Same location as '+family.value+' · '+p.id+' · '+sourceLabel(c.nuclei[p.id]),input));
        }
      }
      if(shared.size)companions.append(node('p','Choose joint locations before entering masses. Only matching saved positions appear below. Record any missing positions separately.','muted'));
      edit();
    };
    if(!group.size)status.textContent='No bound population result on this original acquisition.';
  };
  load.onclick=async()=>{
    if(sourceStudyBusy||fields.disabled||sourceStudy?.name!==original)return;
    sourceStudyBusy=true;sourceStudyControls();status.textContent='Reading registered studies on this acquisition…';
    try{
      const reply=await api('/api/workflow/gegi-studies/population-position-options?'+new URLSearchParams({name:original}));
      status.textContent='';render(reply);
    }catch(error){status.textContent=error.message;}
    finally{sourceStudyBusy=false;sourceStudyControls();}
  };
  return fields;
}
function sourceStudyMixedRateAction(original,artifacts){
  const matches=artifacts.filter(r=>r.kind==='gegi_saved_population_selection_refinement_v1'&&r.binding_status==='bound');
  if(matches.length!==1)return [];
  const saved=matches[0],roots=saved.summary.source_families.filter(r=>r.family_kind==='new_parent');
  const nuclei=roots.filter(r=>r.source_id!=='gegi_mono_gamma_v1'),photons=roots.filter(r=>r.source_id==='gegi_mono_gamma_v1');
  if(!photons.length||!nuclei.length)return [];
  const fields=node('fieldset'),name=node('input'),label=node('label','New rate study name ');
  fields.id='gegi-study-mixed-rates';name.maxLength=48;label.append(name);
  const table=node('table'),head=node('thead'),header=node('tr'),body=node('tbody');
  const sources=[...nuclei,...photons];
  const titles=sources.map(r=>r.family_id+' × '+(r.source_id==='gegi_mono_gamma_v1'?
    r.specification.emitted_photons_per_second+' photons/s':r.specification.activity_Bq+' Bq'));
  for(const text of ['Point',...titles,'Action']){
    const th=node('th',text);th.scope='col';header.append(th);
  }
  head.append(header);table.append(head,body);
  const add=node('button','Add rate point'),save=node('button','Save joint rate profile'),status=node('p','','muted');
  add.type=save.type='button';status.setAttribute('role','status');
  const marginal=node('input'),option=node('label'),priorFields=node('div'),priorStatus=node('p','','muted');
  marginal.type='checkbox';
  option.append(marginal,document.createTextNode(' Integrate a shared external-rate prior declared before observing the group'));
  const masses=new Map();
  const prior=()=>({kind:'common_external_rate_prior_before_observation',components:Array.from(masses,
    ([key,control])=>({photon_rate_scales:JSON.parse(key),mass:control.valueAsNumber}))});
  const grid=()=>Array.from(body.rows,tr=>{
    const [id,...inputs]=tr.querySelectorAll('input');
    const scales=inputs.map((input,i)=>({source_id:sources[i].family_id,scale:input.valueAsNumber}));
    return {id:id.value.trim(),source_activity_scales:scales.slice(0,nuclei.length),photon_rate_scales:scales.slice(nuclei.length)};
  });
  const update=()=>{
    const rows=grid(),vectors=rows.map(r=>[...r.source_activity_scales,...r.photon_rate_scales].map(s=>s.scale));
    save.disabled=rows.length<2||!name.value.trim()||name.value.trim()===original||rows.some(r=>!r.id)||
      new Set(rows.map(r=>r.id)).size!==rows.length||vectors.some(v=>v.some(x=>!Number.isFinite(x)||x<=0))||
      new Set(vectors.map(v=>JSON.stringify(v))).size!==rows.length;
    priorFields.hidden=priorStatus.hidden=!marginal.checked;
    if(!marginal.checked)return;
    const unique=new Set(rows.filter(r=>r.photon_rate_scales.every(v=>Number.isFinite(v.scale)&&v.scale>0))
      .map(r=>JSON.stringify(r.photon_rate_scales)));
    for(const [key,control] of masses){
      if(!unique.has(key)){control.parentElement.remove();masses.delete(key);}
    }
    for(const key of unique){
      if(masses.has(key))continue;
      const text=JSON.parse(key).map(v=>v.source_id+' × '+v.scale).join(', ');
      const label=node('label','Prior mass for '+text+' '),input=node('input');
      input.type='number';input.min='0';input.max='1';input.step='any';
      label.append(input);priorFields.append(label);masses.set(key,input);
    }
    const count=new Set(rows.map(r=>JSON.stringify(r.source_activity_scales))).size;
    const law=prior(),total=law.components.reduce((sum,r)=>sum+r.mass,0);
    const complete=unique.size>=2&&rows.length===count*unique.size;
    priorStatus.textContent=complete?'Assign positive masses summing to 1 across the external-rate vectors.':
      'Include at least two external-rate vectors. Use every vector once for each nuclear rate setting.';
    if(!complete||!law.components.every(r=>r.mass>0&&r.mass<=1)||Math.abs(total-1)>1e-14)save.disabled=true;
  };
  function addPoint(baseline){
    const tr=node('tr');
    for(const [i,text] of ['Point name',...titles].entries()){
      const cell=node('td'),input=node('input');input.setAttribute('aria-label',text);
      if(i){input.type='number';input.min='0';input.step='any';}
      if(baseline){input.value=i?'1':'baseline';input.readOnly=true;}
      cell.append(input);tr.append(cell);
    }
    const action=node('td');
    if(!baseline){
      const remove=node('button','Remove');remove.type='button';
      remove.onclick=()=>{tr.remove();update();};action.append(remove);
    }
    tr.append(action);body.append(tr);update();
  }
  add.onclick=()=>addPoint(false);fields.addEventListener('input',update);addPoint(true);addPoint(false);
  save.onclick=async()=>{
    if(sourceStudyBusy||fields.disabled||save.disabled||sourceStudy?.name!==original)return;
    const request={name:name.value.trim(),source_study:original,source_sha256:saved.sha256,activity_grid:grid()};
    if(marginal.checked)request.background_prior=prior();
    sourceStudyBusy=true;sourceStudyControls();status.textContent='Using the original complete populations and selection records…';
    try{
      const state=await api('/api/workflow/gegi-studies/mixed-rates',request);
      ++sourceStudyGeneration;$('gegi-study-results').replaceChildren();$('gegi-study-list').value='active';
      await refreshSourceStudies();$('gegi-study-name').value=state.name;showSourceStudy(state);
      sourceStudyBusy=false;await openSourceStudyResults();
    }catch(error){status.textContent=error.message;sourceStudyStatus(error.message,true);}
    finally{sourceStudyBusy=false;sourceStudyControls();}
  };
  fields.append(node('legend','Compare nuclear activities and photon emission rates'),
    node('p','Enter a positive multiplier for every rate at each named point. The fixed baseline preserves the saved rates. '+
      'Initial barium follows its caesium source. No new histories or noise draws are generated.','muted'),
    label,table,add,option,priorFields,priorStatus,save,status);
  return [fields];
}
function sourceStudyProjectedRateAction(original){
  const fields=node('fieldset'),load=node('button','Find matching selections'),body=node('div'),status=node('p','','muted');
  fields.id='gegi-study-projected-rates';load.type='button';status.setAttribute('role','status');
  fields.append(node('legend','Use saved projected noise for this rate grid'),
    node('p','Keep the grid, original population densities and observed-code numerators. Use the admitted code cell once plus the saved weighted selection outside it.','muted'),
    load,body,status);
  load.onclick=async()=>{
    if(sourceStudyBusy||fields.disabled||sourceStudy?.name!==original)return;
    sourceStudyBusy=true;sourceStudyControls();body.replaceChildren();status.textContent='Reading registered selections…';
    try{
      const reply=await api('/api/workflow/gegi-studies/population-position-options?'+new URLSearchParams({name:original}));
      if(sourceStudy?.name!==original||!fields.isConnected)return;
      if(!reply.rate_selections.length){
        status.textContent='No registered stable projected selection shares the original populations of this rate grid.';
        return;
      }
      const choose=node('select'),label=node('label','Rate model and saved selection '),name=node('input');
      const target=node('label','New study name '),save=node('button','Save projected rates');
      save.type='button';name.maxLength=48;label.append(choose);target.append(name);
      for(const row of [{key:'',title:'Choose matching evidence'},...reply.rate_selections]){
        const option=node('option',row.title);option.value=row.key;choose.append(option);
      }
      status.textContent='';body.append(label,target,save);
      const enable=()=>{save.disabled=!choose.value||!name.value.trim()||name.value.trim()===original;};
      choose.onchange=name.oninput=enable;enable();
      save.onclick=async()=>{
        if(sourceStudyBusy||fields.disabled||save.disabled||sourceStudy?.name!==original)return;
        sourceStudyBusy=true;sourceStudyControls();status.textContent='Binding saved populations and selection…';
        try{
          const state=await api('/api/workflow/gegi-studies/population-rate-selection',
            {source_study:original,pair:choose.value,name:name.value.trim()});
          ++sourceStudyGeneration;$('gegi-study-results').replaceChildren();$('gegi-study-list').value='active';
          await refreshSourceStudies();$('gegi-study-name').value=state.name;showSourceStudy(state);
          sourceStudyBusy=false;await openSourceStudyResults();
        }catch(error){status.textContent=error.message;sourceStudyStatus(error.message,true);}
        finally{sourceStudyBusy=false;sourceStudyControls();}
      };
    }catch(error){status.textContent=error.message;}
    finally{sourceStudyBusy=false;sourceStudyControls();}
  };
  return fields;
}
function sourceStudyPopulationRates(saved){
  const section=node('section'),table=node('table'),head=node('thead'),header=node('tr'),body=node('tbody');
  const marginal=(saved.rate_profile_kind||saved.kind)==='gegi_saved_population_zero_marginal_profile_v1';
  const photons=saved.points.some(p=>p.photon_rates?.length);
  section.append(node('h4',marginal?'Joint rates with physical zero marks integrated out':'Joint rates on the saved populations'),
    node('p','Original triggers '+saved.selected_original_trigger_ids.join(', ')+' share a single readout. Each row uses the same '+
      saved.population_count+' original populations. The initial barium inventory follows its associated caesium source.'),
    node('p','These finite estimates remain numerically unresolved. Unknown contributions are retained.','muted'));
  if(saved.stable_selection)section.append(node('p','Selection includes the admitted code cell once and the weighted outside estimate over '+
    saved.noise_draws_per_population+' saved projected draws per population. The original grid and its earlier selection are preserved.'));
  const headings=['Point','Nuclear activity (Bq)',...(photons?['External photons per second']:[]),
    'Known log numerator','Known log selection','Known log ratio','Unknown terms','Effective sample size (numerator / selection)'];
  for(const text of headings){const th=node('th',text);th.scope='col';header.append(th);}
  head.append(header);table.append(head,body);
  const number=v=>Number.isFinite(v)?String(v):'Unavailable';
  for(const p of saved.points){
    const tr=node('tr'),th=node('th',p.id+(p.is_baseline?' (baseline)':''));th.scope='row';tr.append(th);
    const rates=p.source_activities_Bq.map(r=>r.source_id+' '+r.activity_Bq).join(', ');
    const external=(p.photon_rates||[]).map(r=>r.source_id+' ('+r.energy_keV+' keV) '+r.emitted_photons_per_second).join(', ');
    const ess=p.concentration;
    for(const value of [rates,...(photons?[external]:[]),number(p.numerator.log_known_estimate),
      number(p.selection.log_known_estimate),number(p.conditional_diagnostic.log_ratio_known_part),
      p.unknown_contributions_present?'Present':'None',
      number(ess.numerator.effective_sample_size)+' / '+number(ess.selection.effective_sample_size)])tr.append(node('td',value));
    body.append(tr);
  }
  const details=node('details');
  details.append(node('summary','Family counts, joint weights, unknown contributions and numerical errors'),
    sourceStudySection('Bound rate profile',saved));
  section.append(table);
  if(saved.background_marginal){
    const mixed=saved.background_marginal;
    section.append(node('h5','After integrating the shared background rate'),node('p',mixed.scope,'muted'));
    for(const p of mixed.points){
      const activities=p.source_activities_Bq.map(r=>r.source_id+' '+r.activity_Bq+' Bq').join(', ');
      section.append(node('p',activities+' · Known log ratio '+number(p.conditional_diagnostic.log_ratio_known_part)+
        (p.unknown_contributions_present?' · Unknown contributions remain.':' · Numerically unresolved.')));
    }
  }
  section.append(node('p',saved.scope,'muted'),details);
  return section;
}
function sourceStudyPopulationIntegral(saved){
  const section=node('section'),number=value=>Number.isFinite(value)?String(value):'Unavailable';
  const refined=saved.selection_estimator==='weighted_inner_noise_mean_not_K_over_M';
  section.append(node('h4',refined?'Fixed-population weighted-noise refinement · numerically unresolved':'Finite-population importance integral · numerically unresolved'),
    node('p',refined?'The full original-ID group '+saved.selected_original_trigger_ids.join(', ')+
      ' and the original populations, outer weights and ADC numerator are unchanged. New selection uses the mean of noise importance weight × selector indicator inside each population, then the original outer population mean. Selected draw counts are not K/M selection probabilities.':
      'Executed saved population factors and numerical convergence are separate. This model keeps the full original-ID group '+saved.selected_original_trigger_ids.join(', ')+
      ' on one union ADC clock, with an explicitly declared quiet electronic state. It integrates complete populations rather than multiplying old event conditional ratios.','muted'));
  const table=node('table'),head=node('thead'),labels=node('tr'),body=node('tbody');
  for(const title of ['Saved factor','Known log estimate','Unknown log upper estimate','Known + unknown log upper estimate']){
    const cell=node('th',title);cell.scope='col';labels.append(cell);
  }
  head.append(labels);table.append(head,body);
  const factors=refined?[['Original numerator',saved.original_numerator],['Original selection',saved.original_selection],
    ['Retained numerator',saved.numerator],['New weighted-noise selection',saved.selection]]:[['Numerator',saved.numerator],['Selection',saved.selection]];
  for(const [label,value] of factors){
    const row=node('tr');for(const cell of [label,number(value.log_known_estimate),number(value.log_unknown_upper_estimate),number(value.log_known_plus_unknown_upper_estimate)])row.append(node('td',cell));body.append(row);
  }
  section.append(table,sourceStudySection(refined?'Numerical known-part log ratio and finite-estimator unknown envelope · not a probability':'Conditional known ratio and finite-estimator unknown envelope',saved.conditional_diagnostic),
    sourceStudySection('Paired population Monte Carlo error',saved.numerical_error),
    node('p',refined?'The formal log-ratio Monte Carlo standard error (MCSE) is '+number(saved.numerical_error.first_order_log_ratio_mcse)+
      '; its status is '+sourceStudyText(saved.numerical_error.status)+'. An empirical value of '+number(saved.numerical_error.empirical_first_order_log_ratio_mcse)+
      ' does not establish exact precision or convergence. Noise-weighted moments are not binomial K/M errors; inner noise draws are not additional independent populations. A positive numerical log ratio is not a normalized conditional probability. Unknown envelopes remain finite-estimator accounting, not confidence intervals.':
      'Ratio availability requires positive known numerator and selection estimates. Numerical Monte Carlo standard error (MCSE) uses independent complete-population samples and their paired covariance; noise draws within one population are not additional population replicates. Boundary selection frequencies retain their limitations. Unknown envelopes are finite-estimator accounting, not confidence intervals.','muted'));
  if(refined)section.append(sourceStudySection('New weighted-noise declaration and unchanged original integral',{
    plan:saved.plan,old_integral_completion:saved.old_integral_completion,old_integral_result:saved.old_integral_result,
    old_integral_declaration:saved.old_integral_declaration,floor_mass:saved.floor_mass,guide_scale:saved.guide_scale,
    population_count:saved.population_count,noise_draws_per_population:saved.noise_draws_per_population,
    evaluated_new_noise_draws:saved.evaluated_new_noise_draws,maximum_outer_importance_weight:saved.maximum_outer_importance_weight,
    maximum_noise_importance_weight:saved.maximum_noise_importance_weight,estimator:saved.estimator,
    original_conditional_diagnostic:saved.original_conditional_diagnostic,original_numerical_error:saved.original_numerical_error}));
  const details=node('details');details.append(node('summary','Bound original observations, physical model and saved execution'),
    sourceStudySection('Original-ID/ADC/model identity',{archive:saved.archive,observation:saved.observation,target_population:saved.target_population,
      proposal:saved.proposal,execution:saved.execution,electronic_initial_state:saved.electronic_initial_state,
      common_measure:saved.common_measure,source_families:saved.source_families}),
    sourceStudySection('Saved independent population inputs',saved.rows),
    sourceStudySection('Unknown original population IDs',{numerator:saved.numerator.unknown_population_ids,selection:saved.selection.unknown_population_ids}));
  section.append(details,node('p',saved.scope,'muted'));return section;
}
function sourceStudyArrivalAnchorRefinements(results){
  const section=node('section'),number=value=>Number.isFinite(value)?String(value):'Unavailable';
  section.append(node('h4','Selection-unknown bounds refined · source accuracy unresolved'),
    node('p','Saved selector decisions prove that the certified activity groups start strictly after the original trigger anchor and cannot own it. Only these unknown selection contributions are excluded. Original factors, selected counts, known-part ratio and paired Monte Carlo standard error remain unchanged.','muted'));
  const table=node('table'),head=node('thead'),labels=node('tr'),body=node('tbody');
  for(const title of ['Original ID','Arrival rows','Saved noise decisions','Original unknown decisions','Proved not original anchor','Remaining selection unknown','Unchanged known-part log ratio','Unchanged paired log-ratio MCSE']){
    const cell=node('th',title);cell.scope='col';labels.append(cell);
  }
  head.append(labels);table.append(head,body);
  for(const saved of results){
    const proof=saved.anchor_ownership_summary,row=node('tr');
    for(const value of [saved.original_trigger_id,proof.arrival_rows,proof.evaluated_noise_draws,
      proof.original_unknown_noise_draws,proof.proved_not_anchor_noise_draws,saved.selection_remaining_unknown,
      number(saved.summary.conditional_diagnostic.log_conditional_estimate),number(saved.numerical_error.first_order_log_ratio_mcse)])row.append(node('td',String(value)));
    body.append(row);
  }
  section.append(table,node('p','Zero remaining selection unknown concerns this declared finite model and original anchor only. It does not recover original ID 30 through interaction reconstruction, establish physical source accuracy or coverage, or justify a product across observed events. Numerical limitations remain those of the unchanged paired estimator.','muted'));
  for(const saved of results){
    const details=node('details');details.append(node('summary','Original ID '+saved.original_trigger_id+' · saved proof and remaining limitations'),
      sourceStudySection('Original target and preserved group',{source_result:saved.source_result,anchor_ownership:saved.anchor_ownership,
        selected_original_trigger_ids:saved.selected_original_trigger_ids,uncovered_original_trigger_ids:saved.uncovered_original_trigger_ids,
        arrival_prior:saved.arrival_prior,conditioning_frame_definition:saved.conditioning_frame_definition,
        library:saved.library,source_mm:saved.source_mm}),
      sourceStudySection('Selection bound and invariants',{selection_remaining_unknown:saved.selection_remaining_unknown,
        anchor_ownership_summary:saved.anchor_ownership_summary,point_and_error_unchanged:saved.point_and_error_unchanged,
        summary:saved.summary,numerical_error:saved.numerical_error,source_inference_status:saved.source_inference_status,
        interaction_reconstruction_status:saved.interaction_reconstruction_status}),
      sourceStudySection('Saved derivation and original computation counts',{
        anchor_refinement:saved.anchor_refinement,original_computation_counts:saved.original_computation_counts,
        new_noise:saved.new_noise,new_scores:saved.new_scores,new_native:saved.new_native,
        new_selector_evaluations:saved.new_selector_evaluations,reused_saved_noise_draws:saved.reused_saved_noise_draws}),
      node('p',saved.scope,'muted'));section.append(details);
  }
  return section;
}
function sourceStudyParentArrivals(results){
  const section=node('section'),number=value=>Number.isFinite(value)?String(value):'Unavailable';
  section.append(node('h4','Complete-parent arrival-time models · separate original IDs'),
    node('p','Each result conditions one complete parent on its declared finite uniform arrival-time interval relative to that original trigger. The interval does not move or redefine the original pre-code frames. These per-event targets are not multiplied into a joint likelihood.','muted'));
  const table=node('table'),head=node('thead'),labels=node('tr'),body=node('tbody');
  for(const title of ['Original ID','Arrival interval · ns','Proposal count','Nonzero arrival rows / all rows','Known log numerator','Known log selection','Known-part log ratio','Paired log-ratio MCSE','Unknown numerator / selection rows','Reused zero-noise draws']){
    const cell=node('th',title);cell.scope='col';labels.append(cell);
  }
  head.append(labels);table.append(head,body);
  for(const saved of results){
    const row=node('tr'),summary=saved.summary;
    for(const value of [saved.original_trigger_id,'['+saved.arrival_prior.bounds_ns.join(', ')+']',saved.proposal_count,
      saved.nonzero_arrival_row_count+' / '+saved.arrival_row_count,number(summary.numerator.log_known_weighted_sum),
      number(summary.selection.log_known_weighted_sum),number(summary.conditional_diagnostic.log_conditional_estimate),
      number(saved.numerical_error.first_order_log_ratio_mcse),summary.numerator.unknown_arrival_row_count+' / '+summary.selection.unknown_arrival_row_count,
      saved.reused_zero_noise_draws])row.append(node('td',String(value)));
    body.append(row);
  }
  section.append(table);
  for(const saved of results){
    const details=node('details');details.append(node('summary','Original ID '+saved.original_trigger_id+' · '+sourceStudyText(saved.status)),
      sourceStudySection('Declared arrival prior and unchanged conditioning frames',{
        arrival_prior:saved.arrival_prior,conditioning_frame_definition:saved.conditioning_frame_definition,
        selected_original_trigger_ids:saved.selected_original_trigger_ids,uncovered_original_trigger_ids:saved.uncovered_original_trigger_ids,
        source_mm:saved.source_mm,library:saved.library,initial_parent_count:saved.initial_parent_count}),
      sourceStudySection('Saved onset guidance and exact zero-response reuse',{
        proposal_count:saved.proposal_count,proposal_status_counts:saved.proposal_status_counts,proposal_kind_counts:saved.proposal_kind_counts,
        onset_samples_per_parent:saved.onset_samples_per_parent,nonzero_parent_count:saved.nonzero_parent_count,
        zero_aggregate:saved.zero_aggregate,zero_reuse:saved.zero_reuse,new_onset_draws:saved.new_onset_draws,
        new_scores:saved.new_scores,new_noise:saved.new_noise,reused_zero_noise_draws:saved.reused_zero_noise_draws}),
      sourceStudySection('Paired numerical error and unknown contributions',{summary:saved.summary,numerical_error:saved.numerical_error}),
      node('p',saved.scope,'muted'));section.append(details);
  }
  section.append(node('p','The numerical proposal preserves the declared physical prior through its saved prior/proposal ratio. Paired Monte Carlo standard error separates arrival-time sampling and conditional selection noise where estimable; it does not measure finite-library physical accuracy or calibrated coverage. A known-part ratio with unknown contributions remains incomplete. Fixed-onset source mixtures use a different target and do not accept these results.','muted'));
  return section;
}
function sourceStudyParentSourceMixture(mixture){
  const section=node('section'),number=value=>Number.isFinite(value)?String(value):'Unavailable';
  const table=(titles,rows)=>{const element=node('table'),head=node('thead'),labels=node('tr'),body=node('tbody');for(const text of titles){const cell=node('th',text);cell.scope='col';labels.append(cell);}head.append(labels);element.append(head,body);for(const values of rows){const row=node('tr');for(const value of values)row.append(node('td',String(value)));body.append(row);}return element;};
  section.append(node('h4','Saved complete-parent source mixture'),node('p','Initial-parent priors precede pre-code evidence. Each component already retains its complete original 1/N parent measure and pre evidence. These are not photon weights or activities; original observed IDs remain separate.','muted'),
    sourceStudySection('Full original-ID group and saved availability',{status:mixture.status,selected_original_trigger_ids:mixture.selected_original_trigger_ids,
      covered_original_trigger_ids:mixture.covered_original_trigger_ids,missing_original_trigger_ids:mixture.missing_original_trigger_ids,unknown_original_trigger_ids:mixture.unknown_original_trigger_ids}));
  section.append(table(['Declared source component','Position · mm','Initial-parent prior','Normalized initial-parent share','Original library'],mixture.components.map((row,index)=>[
    'Component '+(index+1),row.source_mm?row.source_mm.join(', '):'Unavailable',number(row.initial_parent_weight),number(row.normalized_initial_parent_share),row.library_id||sourceStudyText(row.status)])));
  section.append(table(['Original ID','Status','Known log numerator','Known log selection','Complete-mixture log ratio','Finite-MC log lower','Finite-MC log upper','Unknown parent-prior mass','Selection-noise log MCSE'],mixture.events.map(row=>[
    row.original_trigger_id,sourceStudyText(row.status),number(row.numerator.log_known_weighted_sum),number(row.selection.log_known_weighted_sum),
    number(row.conditional_diagnostic.log_conditional_estimate),number(row.conditional_diagnostic.log_known_unknown_envelope_lower),number(row.conditional_diagnostic.log_known_unknown_envelope_upper),
    number(row.normalized_initial_parent_unknown_mass),number(row.numerical_error.first_order_log_ratio_mcse)])));
  for(const event of mixture.events){const details=node('details');details.append(node('summary','Original ID '+event.original_trigger_id+' · component evidence and numerical covariance'),
    sourceStudySection('Saved components',event.components),sourceStudySection('Missing, unsupported or incompatible inputs',event.unavailable_components_or_identity),
    sourceStudySection('Numerical covariance and availability',event.numerical_error));section.append(details);}
  section.append(node('p','A partial known-component ratio is not presented as a complete mixture. Numerical error concerns the directly saved fresh selection-noise estimators; finite-library model and physical uncertainty remain separate.','muted'),node('p',mixture.scope,'muted'));
  return section;
}
function sourceStudyBackgroundMixture(mixture){
  const section=node('section'),number=value=>Number.isFinite(value)?String(value):'Unavailable';
  section.append(node('h4','Finite saved background-history mixture'),node('p','Status: '+sourceStudyText(mixture.status)+'. '+
    'Full selected original IDs: '+mixture.selected_original_trigger_ids.join(', ')+'. '+
    'This single-case library covers original ID '+sourceStudyText(mixture.original_trigger_id)+
    '; uncovered original IDs remain unavailable: '+(mixture.uncovered_original_trigger_ids.join(', ')||'None')+'.'));
  const table=node('table'),head=node('thead'),labels=node('tr'),body=node('tbody');
  for(const title of ['Saved case','Prior weight · before pre codes','Saved log pre evidence · scaled D','Log library weight · after pre codes','Library weight · after pre codes','Status']){
    const cell=node('th',title);cell.scope='col';labels.append(cell);
  }
  head.append(labels);table.append(head,body);
  for(const [index,component]of mixture.components.entries()){
    const row=node('tr'),label=node('td','Case '+(index+1)+' · '+(component.input_kind==='known_history_pair'?'known native history':'zero external current / residual two-pole state'));
    label.title=component.id;row.append(label,node('td',number(component.prior_weight)),node('td',number(component.pre_evidence?.log_scaled_evidence)),
      node('td',number(component.conditional_library_log_weight_after_pre)),
      node('td',component.conditional_library_weight_after_pre===0&&Number.isFinite(component.conditional_library_log_weight_after_pre)?'Below floating-point range; retained in log form':number(component.conditional_library_weight_after_pre)),
      node('td',sourceStudyText(component.status)));body.append(row);
  }
  section.append(table,node('p','After-pre weights apply only inside this explicitly declared finite library. Unknown pre evidence remains unavailable and does not receive zero weight. Conditional ratios are not averaged.','muted'),
    sourceStudySection('Saved weighted numerator, selection and finite-MC diagnostic',{
      formula:mixture.formula,numerator:mixture.numerator,selection:mixture.selection,
      conditional_diagnostic:mixture.conditional_diagnostic,numerical_error:mixture.numerical_error,
      unavailable_components_or_identity:mixture.unavailable_components_or_identity}),node('p',mixture.scope,'muted'));
  return section;
}
function sourceStudyFractionProfile(profile){
  const section=node('section'),number=value=>Number.isFinite(value)?String(value):'Unavailable';
  const estimate=(value,zero)=>zero?'−∞ · zero estimate':number(value);
  const table=(headings,rows)=>{
    const element=node('table'),head=node('thead'),labels=node('tr'),body=node('tbody');
    for(const title of headings){const cell=node('th',title);cell.scope='col';labels.append(cell);}
    head.append(labels);element.append(head,body);
    for(const values of rows){const row=node('tr');for(const value of values)row.append(node('td',String(value)));body.append(row);}
    return element;
  };
  section.append(node('h4','Two-source emitted-photon fraction profile'),
    node('p','Component '+profile.component_ids[0]+' has weight f; component '+profile.component_ids[1]+' has weight 1 − f. '+
      'The same saved estimators are reused across grid points; their covariance enters the pair contrasts. '+
      'These are finite-grid conditional known estimates, not continuous source fits, confidence intervals or source activities.','muted'));
  for(const [title,saved]of [['Full selected group',profile.full_profile],['Modeled subset',profile.modeled_subset_profile]]){
    const panel=node('section');panel.append(node('h4',title+' · original IDs '+saved.original_trigger_ids.join(', ')));
    if(saved.excluded_original_trigger_ids?.length)panel.append(node('p','Excluded from this subset, retained in the full group: '+saved.excluded_original_trigger_ids.join(', ')+'.'));
    panel.append(table(['f','Status','Known log value','Finite-MC unknown log lower','Finite-MC unknown log upper','Numerical log-value MCSE','Unknown contributions'],
      saved.curve.map(row=>[row.fraction_first_component,sourceStudyText(row.status),estimate(row.log_known_part,row.known_part_is_zero),
        estimate(row.log_finite_mc_unknown_envelope_lower,row.finite_mc_lower_is_zero),estimate(row.log_finite_mc_unknown_envelope_upper,row.finite_mc_upper_is_zero),
        number(row.numerical_error.first_order_log_profile_mcse),sourceStudyText(row.unknown_contributions_present)])),
      sourceStudySection(title+' · finite-grid maximum, endpoints and flatness',saved.finite_grid_maximum));
    const covariance=saved.numerical_error.covariance_matrix;
    if(covariance)panel.append(node('h4','Shared-estimator numerical log-value covariance'),table(['f \\ f',...profile.photon_fraction_grid],
      covariance.map((row,index)=>[profile.photon_fraction_grid[index],...row.map(number)])));
    else panel.append(sourceStudySection('Numerical covariance availability',saved.numerical_error));
    panel.append(node('h4','Pair contrasts on this declared grid'),table(['Left f','Right f','Log right − left','Numerical contrast MCSE','Finite-MC unknown log lower','Finite-MC unknown log upper','Numerical status'],
      saved.grid_pair_contrasts.map(row=>[row.left_fraction,row.right_fraction,number(row.log_right_minus_left),number(row.first_order_log_contrast_mcse),
        number(row.log_finite_mc_unknown_envelope_lower),number(row.log_finite_mc_unknown_envelope_upper),sourceStudyText(row.numerical_error_status)])));
    section.append(panel);
  }
  section.append(node('p',profile.scope,'muted'));return section;
}
function sourceStudyComparison(comparison){
  const section=node('section'),number=value=>Number.isFinite(value)?String(value):'Unavailable';
  const ids=value=>Array.isArray(value)?value.length?value.join(', '):'None':'Unavailable';
  section.append(node('h4','Source hypotheses comparison'),
    node('p','Status: '+sourceStudyText(comparison.status)+' · Full joint status: '+sourceStudyText(comparison.full_joint_status)+'.'),
    node('p','Common modeled original IDs: '+ids(comparison.common_modeled_original_trigger_ids)+'.'),
    node('p','MCSE means Monte Carlo standard error of the saved numerical estimate. Scores use the common modeled-ID subset; numerical stream independence does not establish physical-event independence or calibrated source probabilities.','muted'));
  const sourceTable=node('table'),sourceHead=node('thead'),sourceLabels=node('tr'),sourceBody=node('tbody');
  for(const text of ['Source ID','x, y, z · mm','Common modeled IDs','Log score','Log-score MCSE','IDs with unknown contributions','Missing IDs','Status']){const cell=node('th',text);cell.scope='col';sourceLabels.append(cell);}
  sourceHead.append(sourceLabels);sourceTable.append(sourceHead,sourceBody);
  for(const source of comparison.sources){
    const row=node('tr');
    for(const value of [source.source_id,Array.isArray(source.source_mm)?source.source_mm.join(', '):'Unavailable',ids(source.score_original_trigger_ids),
      number(source.log_score),number(source.first_order_log_score_mcse),ids(source.unknown_original_trigger_ids),ids(source.missing_original_trigger_ids),sourceStudyText(source.status)])row.append(node('td',String(value)));
    sourceBody.append(row);
  }
  section.append(sourceTable);
  if(comparison.contrasts.length){
    const table=node('table'),head=node('thead'),labels=node('tr'),body=node('tbody');
    for(const text of ['Left source','Right source','Log right − left','Contrast MCSE','Status']){const cell=node('th',text);cell.scope='col';labels.append(cell);}
    head.append(labels);table.append(head,body);
    for(const contrast of comparison.contrasts){
      const row=node('tr');
      for(const value of [contrast.left_source_id,contrast.right_source_id,number(contrast.log_right_minus_left),
        number(contrast.first_order_log_contrast_mcse),sourceStudyText(contrast.status)])row.append(node('td',String(value)));
      body.append(row);
    }
    section.append(table);
  }
  const details=node('details');details.append(node('summary','Comparison scope and saved error provenance'),sourceStudySection('Saved comparison metadata',comparison));
  section.append(details);return section;
}
function sourceStudyIncidentAction(original){
  const section=node('section'),label=node('label','New study name '),input=node('input');
  input.id='gegi-study-incident-name';input.maxLength=48;input.value=original.slice(0,41)+'-source';
  input.addEventListener('input',sourceStudyControls);label.append(input);
  const button=node('button','Save common-source evidence'),status=node('p','','muted');
  button.id='gegi-study-incident-source';button.type='button';status.setAttribute('role','status');
  button.addEventListener('click',async()=>{
    if(sourceStudyBusy||sourceStudy?.name!==original)return;
    const name=input.value.trim();
    sourceStudyBusy=true;sourceStudyControls();status.textContent='Reading saved paths and pairing original draws…';
    try{
      const state=await api('/api/workflow/gegi-studies/incident-source',{source_study:original,name});
      ++sourceStudyGeneration;$('gegi-study-results').replaceChildren();$('gegi-study-list').value='active';
      await refreshSourceStudies();$('gegi-study-name').value=state.name;showSourceStudy(state);
      sourceStudyBusy=false;await openSourceStudyResults();
    }catch(error){
      status.textContent=error.message;sourceStudyStatus(error.message,true);
    }finally{sourceStudyBusy=false;sourceStudyControls();}
  });
  section.append(node('h4','Compare the saved results at each source position'),
    node('p','Keep all original triggers and compare the original factors with their period sums. This saves a separate study without new simulations or noise draws.','muted'),
    label,button,status);
  return section;
}
function sourceStudyFiniteAction(original,saved){
  const section=node('section'),points=saved.inputs.source_points;
  section.append(node('h4','Conditional estimate on a finite set of positions'));
  if(saved.inputs.original_draws_per_event<2||points.length<2||
     saved.hypotheses.some(h=>h.period_sum.dependence!=='isolated_independent_photons'||
       h.period_sum.joint_error.status!=='empirical_first_order_only'||
       h.period_sum.events.some(e=>!e.ratio_available||e.unbounded_pre_indices.length||
         e.numerator_unknown_indices.length||e.selection_unknown_indices.length))||
     saved.paired_source_contrasts.some(c=>c.period_sum.numerical_error.status!=='empirical_first_order_only')){
    section.append(node('p','Unavailable. This study lacks the complete joint evidence and paired numerical errors required for a position estimate.','muted'));
    return section;
  }
  const checks=sourceStudyEntries.filter(row=>row.common_source&&!row.archived&&row.name!==original);
  if(!checks.length){
    section.append(node('p','Unavailable. No other registered common-source result is available for an independent numerical comparison.','muted'));
    return section;
  }
  const fields=node('fieldset'),check=node('select'),name=node('input'),confirm=node('input');
  fields.id='gegi-study-finite-source';name.maxLength=48;confirm.type='checkbox';
  fields.append(node('legend','Use saved evidence only'));
  const add=(text,control)=>{const label=node('label',text+' ');label.append(control);fields.append(label);};
  for(const value of ['',...checks.map(c=>c.name)]){
    const option=node('option',value||'Choose an independent calculation');option.value=value;check.append(option);
  }
  add('Saved calculation on the same observations',check);
  add('New study name',name);
  add('These are all possible source positions. The prior masses condition on selection of this group and its pre-trigger frames.',confirm);
  const mass=label=>{
    const input=node('input');input.type='number';input.min='0';input.max='1';input.step='any';
    add(label,input);return input;
  };
  const masses=points.map(p=>mass('Prior mass for '+p.id+' at ('+p.source_mm.join(', ')+') mm'));
  const level=mass('Requested credible probability (0 to 1, excluding 0)');
  const button=node('button','Save conditional estimate'),status=node('p','','muted');
  button.type='button';status.setAttribute('role','status');
  const update=()=>{
    const total=masses.reduce((s,input)=>s+input.valueAsNumber,0);
    button.disabled=!check.value||!confirm.checked||!name.value.trim()||[original,check.value].includes(name.value.trim())||
      ![level,...masses].every(input=>input.valueAsNumber>0&&input.valueAsNumber<=1)||Math.abs(total-1)>1e-14;
    status.textContent=Number.isFinite(total)?'Total prior mass: '+total+'. Each mass must be positive and the sum must be 1.':
      'Supply a positive mass for every position. The masses must sum to 1.';
  };
  fields.addEventListener('input',update);fields.append(button,status);update();
  button.addEventListener('click',async()=>{
    if(button.disabled||fields.disabled||sourceStudyBusy||sourceStudy?.name!==original)return;
    const prior={kind:'exhaustive_positions_given_selected_group_and_pre_frames',credible_mass:level.valueAsNumber,
      points:points.map((p,i)=>({id:p.id,source_mm:p.source_mm,mass:masses[i].valueAsNumber}))};
    sourceStudyBusy=true;sourceStudyControls();status.textContent='Comparing the saved observations, numerical streams and uncertainties…';
    try{
      const state=await api('/api/workflow/gegi-studies/finite-source',{source_study:original,
        independent_study:check.value,name:name.value.trim(),conditioned_prior:prior});
      ++sourceStudyGeneration;$('gegi-study-results').replaceChildren();$('gegi-study-list').value='active';
      await refreshSourceStudies();$('gegi-study-name').value=state.name;showSourceStudy(state);
      sourceStudyBusy=false;await openSourceStudyResults();
    }catch(error){status.textContent=error.message;sourceStudyStatus(error.message,true);}
    finally{sourceStudyBusy=false;sourceStudyControls();}
  });
  section.append(fields);return section;
}
function sourceStudyVoltageProducts(signals,id){
  const fmt=sourceStudyNumber;
  const block=signals.blocks.find(r=>r.original_trigger_id===id);
  const family=i=>signals.families[i][1];
  const lib=block.terms.some(t=>t.primary.forward_library_error);
  const table=(label,rows)=>sourceStudyRows([label,'Primary','Error',...(lib?['Library error']:[]),'Second','Error'],
    rows.map(([title,t])=>[title,fmt(t.primary.mean_V2),sourceStudyError(t.primary.numerical_integration),
      ...(lib?[sourceStudyError(t.primary.forward_library_error)]:[]),fmt(t.independent_check.mean_V2),
      sourceStudyError(t.independent_check.numerical_integration)]));
  return sourceStudyDetails('Source voltages on the selected samples',panel=>{
    panel.append(node('p','Mean squares across all channels and '+block.sample_count+' samples, in V². Pair terms include the factor of two. A negative term measures cancellation and a positive term measures reinforcement. All terms use complete simulated responses before noise and digitization.','muted'));
    if(block.grouped?.net_designated){
      const names={designated:'Designated group',other:'Other families',cross:'Between groups',net_designated:'Total minus other families alone'};
      panel.append(node('p','Designated group · '+signals.designated_indices.map(family).join(', ')+'. The last row combines this group with its cross term on each population. All weights stay fixed.','muted'),
        table('Group',Object.entries(names).map(([key,label])=>{
          const item=block.grouped[key];
          return [label,item.term_index==null?item:block.terms[item.term_index]];
        })));
    }
    panel.append(table('Source or pair',block.terms.map(t=>{
        const [i,j]=t.family_indices||[];
        return [i==null?'Total signal':i===j?family(i):family(i)+' × '+family(j),t];
      })),
      node('p','Largest absolute difference between the direct total and sum of terms in either run · '+fmt(block.max_abs_closure_V2)+' V². The total uses the original summed waveform.','muted'));
  });
}
function sourceStudyDepositCoincidences(report){
  const area=node('section');
  area.append(node('h5','Simulated histories given the complete readout'),node('p',report.scope,'muted'));
  const timing=report.readout_timing;
  const signals=timing?.voltage_products,voltage=node('div');
  if(signals?.status==='unavailable_saved_family_products'){
    area.append(node('p','The saved readouts lack complete per-family voltage products. Timing remains available.','muted'));
  }
  if(timing?.status==='unavailable_saved_response'){
    area.append(node('p','Sample timing unavailable for population '+timing.population_id+' in the '+sourceStudyText(timing.lane)+' integration.'));
  }else if(timing?.anchor_columns){
    area.append(node('p',timing.sample_count+' distinct samples. Drift spans start at onset and end before the last knot. A history counts once per sample even when several of its drift groups overlap.','muted'));
  }
  if(!report.windows.length){
    area.append(node('p',sourceStudyText(report.status)));return area;
  }
  const pair=report.cobalt_line_pair,cs=report.cesium;
  const labels={all_windows_occupied:'Deposits in every window',
    multiple_histories_in_union:'At least two histories in the group',
    multiple_new_isotopes_in_union:'Different new parent isotopes in the group',
    one_history_in_several_windows:'One history deposits in several windows',
    one_history_in_all_windows:'One history deposits in every window',
    shared_step_in_overlapping_windows:'Same deposit in overlapping windows',
    one_history_in_disjoint_windows:'One history deposits in disjoint windows',
    no_deposit:'No deposit',multiple_histories:'Two or more separate histories',
    multiple_new_isotopes:'Different new parent isotopes',
    multiple_ion_photons_one_history:'Multiple nuclear photon branches of one history',
    initial_inventory:'Initial daughter inventory',external_photon:'External photon',
    new_cs_ba137m_descendant:'New Cs-137 · explicit Ba-137m ancestor',
    new_cs_other_ancestry:'New Cs-137 · no explicit Ba-137m ancestor recorded',
    new_cs_direct_branch:'Of these · branch from a direct non-ion child of Cs-137',
    new_and_initial_barium:'New Cs daughter descendants and initial inventory both contribute',
    cs_then_ba_same_occurrence:'Earlier Cs branch and later Ba-137m descendant · same parent',
    cs_then_ba_different_occurrences:'Earlier Cs branch and later Ba-137m descendant · different parents',
    cs_then_initial_barium:'Earlier Cs branch and later initial Ba-137m inventory',
    cs_shared_parent_given_ordered_pair:'At least one same-parent link given an earlier Cs branch and later identified Ba',
    co_shared_parent_given_resolved_pair:'At least one shared parent given deposits from both identified lines',
    co_drift_same_parent:'Both lines by the trigger · one shared parent in drift',
    co_drift_separate_parents:'Both lines by the trigger · separate parents in drift',
    co_drift_unknown_line:'Unresolved cobalt line ancestry by the trigger · parent in drift',
    neither_line:'Neither line',first_line_only:'First line only',second_line_only:'Second line only',
    same_parent_only:'Both lines · same parent only',different_parents_only:'Both lines · different parents only',
    same_and_different_parents:'Both lines · both pairings occur',unknown_line_ancestry:'Unknown line ancestry',
    anchor_no_drift_zero_mean:'Trigger sample · no drift span, zero mean',
    anchor_tail_only:'Trigger sample · nonzero tail only',
    anchor_one_drift_history:'Trigger sample · one history in drift span',
    anchor_multiple_drift_histories:'Trigger sample · multiple histories in drift spans',
    anchor_drift_before_window:'Trigger sample · all active drift groups started before the window',
    anchor_drift_in_window:'Trigger sample · all active drift groups started in the window',
    anchor_drift_both_starts:'Trigger sample · earlier and in-window drift groups',
    drift_all_have_deposits:'Every drifting history has a deposit by the trigger sample',
    drift_none_have_deposits:'No drifting history has a deposit by the trigger sample',
    drift_some_have_deposits:'Some drifting histories have a deposit by the trigger sample',
    separate_drift_and_deposits:'Drift and deposits come from disjoint histories at a trigger',
    anchor_overlapping_groups_within_history:'Trigger sample · overlapping drift groups from the same history',
    overlapping_groups_within_history_at_any_anchor:'One history has overlapping drift groups at a trigger sample',
    pre_window_drift_at_any_anchor:'At least one trigger sample includes drift from before its window',
    different_isotopes_in_drift:'Same trigger sample · drift from different new isotopes',
    inventory_and_new_isotope_in_drift:'Same trigger sample · initial inventory and a new isotope in drift',
    external_photon_and_new_isotope_in_drift:'Same trigger sample · external photon and a new isotope in drift',
    drift_overlap_in_window:'Overlapping drift spans at a window sample',
    drift_overlap_in_union:'Overlapping drift spans at any original sample',
    drift_overlap_at_any_anchor:'Overlapping drift spans at a trigger sample',
    tail_only_at_any_anchor:'Nonzero tail only at a trigger sample',
    same_history_drift_at_multiple_anchors:'One history in drift spans at multiple trigger samples'};
  const families=report.deposit_families||[];
  if(report.designated_families){
    labels.designated_source_deposit='Deposit from the designated group';
    labels.designated_deposit_in_active_group='Designated deposit by a trigger · its group still in drift';
    area.append(node('p','Designated group · '+report.designated_families.join(', ')+'. A positive step in any selected window counts once for the group. This includes initial daughters linked to a designated parent. Signals outside the window can still affect the readout.','muted'));
    const where=report.designated_locations;
    if(where?.designated_source_deposit)area.append(sourceStudyConditionalPosition(
      'Location with and without a designated deposit in the observation',where.designated_source_deposit,
      ['No designated deposit','At least one designated deposit']));
    if(where?.designated_deposit_in_active_group)area.append(sourceStudyConditionalPosition(
      'Location by drift of the designated deposit group at a trigger',where.designated_deposit_in_active_group,
      ['No matching drift group','Matching drift group']));
  }
  if(report.pair_locations){
    const {co_shared_parent_given_resolved_pair:co,cs_shared_parent_given_ordered_pair:cs}=report.pair_locations;
    area.append(node('p','Each location uses the pair mass at every candidate before combining candidates. A shared parent counts once even when unrelated pairs coexist. Populations without an eligible pair contribute to selection only.','muted'));
    if(co)area.append(sourceStudyConditionalPosition('Location given both identified Co-60 lines',co,
      ['Separate parents only','At least one shared parent']));
    if(cs)area.append(sourceStudyConditionalPosition('Location given ordered Cs-137 and Ba-137m deposits',cs,
      ['Other origins only, including initial Ba','At least one shared Cs parent']));
  }
  const clock=report.readout_timing;
  if(clock?.drift_deposit_states&&report.designated_families)area.append(node('p','For the designated group and cobalt lines, each matching deposit must belong to the original response group still in drift at that trigger. The other history rows use parent identity alone.','muted'));
  if(clock?.drift_deposit_states)area.append(node('p','Drift is evaluated at the original trigger sample. These matches count deposits from the first sample through that trigger. Disjoint histories require both drift and deposits at the same observation, with no shared occurrence. The group counts a match at any trigger once.','muted'));
  const rateStates=new Map(),rateSections=new Map(),rateNames=[],givenActive=[];
  if(report.rate_deposits?.length){
    const resolved=report.rate_deposits[0].inactive;
    area.append(node('p',resolved?
      'Each optional source has three mutually exclusive states. The rate applies to the whole acquisition. Deposits refer to the selected sample span or union, including linked initial Ba for Cs. One simulated population can support both rate states.':
      'For each optional source, compare deposits here with the probability of a positive rate for the whole acquisition. Linked initial Ba deposits count with Cs.','muted'));
    for(const r of report.rate_deposits){
      if(!r.inactive){
        labels[r.feature]=sourceStudyActiveLabel(r)+' · at least one deposit. Positive rate probabilities · '+
          sourceStudyNumber(r.positive_rate_probability)+' and '+sourceStudyNumber(Math.exp(r.independent_positive_rate_log_probability));
        continue;
      }
      const off='inactive_'+r.feature;
      rateStates.set(off,r.inactive);
      rateSections.set(off,sourceStudyActiveLabel(r));
      rateNames.push(off,r.active_without_deposit,r.feature);
      labels[off]='Zero rate';
      labels[r.active_without_deposit]='Positive rate · no deposit';
      labels[r.feature]='Positive rate · at least one deposit';
      if(r.deposit_given_active){
        givenActive.push(r.deposit_given_active);
        labels[r.deposit_given_active]=sourceStudyActiveLabel(r);
      }
    }
  }
  if(families.length){
    labels.multiple_deposit_families='Two or more source families';
    for(const r of families){
      const label=r.family_id+' · '+sourceLabel(r.source_id)+
        (r.associated_cs_source_id?' (initial inventory linked to '+r.associated_cs_source_id+')':'');
      labels[r.alone]=label+' alone';
      labels[r.shared]=label+' with another family';
      labels[r.all_windows]=label+' in every window';
    }
    area.append(node('p','No deposit, each family alone and two or more families cover all populations. A family can contribute through several histories. In the group view, deposits from different families can fall in different windows.','muted'));
  }
  if(pair?.lines){
    const names=pair.lines.map(r=>r.name+' ('+r.window_keV.join('–')+' keV)');
    area.append(node('p','Cobalt-60 · '+names.join(' and ')+'. The two windows apply to photon energies at emission. Each simulated population contributes to one line pattern, including unknown ancestry.','muted'));
    if(pair.drifting_parents)area.append(node('p','The drift rows require a deposit from each line by the same trigger and drift from the contributing parents at that sample. Both pairings can occur. The group counts each pattern once across triggers.','muted'));
  }else if(pair)area.append(node('p','The saved cobalt libraries have no common pair of line windows.'));
  if(cs?.ordered_links.length){
    area.append(node('p','Cs-137 links use a direct non-ion branch in an earlier window ending before the later window starts. A simulated population may contain both same-parent and different-parent links. Each group row counts that population once.','muted'));
  }
  if(cs?.conditional_pair)area.append(node('p','Each population with a qualifying pair counts once. The Ba denominator includes initial inventory, which has no new Cs parent.','muted'));
  if(pair?.conditional_pair)area.append(node('p','The cobalt range assigns all unresolved ancestry to either side. It describes uncertainty about the parent identity. Sampling errors are separate.','muted'));
  const pick=node('select'),label=node('label','Original observation '),span=node('p'),table=node('table');
  const head=node('thead'),header=node('tr'),body=node('tbody');
  const blocks=report.group?[report.group,...report.windows]:report.windows;
  const library=Object.values(blocks[0].features).some(r=>r.primary.forward_library_error);
  for(const row of blocks)pick.append(node('option',row.original_trigger_ids?'Group '+row.original_trigger_ids.join(', '):'Trigger '+row.original_trigger_id));
  for(const title of ['History pattern','Primary probability','Numerical error',...(library?['Library error']:[]),
    'Second probability','Numerical error','Numerical evidence']){
    const th=node('th',title);th.scope='col';header.append(th);
  }
  head.append(header);table.append(head,body);label.append(pick);
  const show=()=>{
    const window=blocks[pick.selectedIndex];body.replaceChildren();
    voltage.replaceChildren();
    if(window.deposited_energy)voltage.append(sourceStudyDetails('Energy deposited in germanium',panel=>{
      const fmt=sourceStudyNumber;
      const names={first_line:pair?.lines?.[0].name,second_line:pair?.lines?.[1].name,
        unknown_line_ancestry:'Unresolved line ancestry',other_cobalt_steps:'Other cobalt steps',
        new_cs_direct_branch:'Direct Cs-137 branch',new_cs_ba137m_descendant:'Ba-137m from new Cs-137',
        remaining_cs_ancestry:'Other or unresolved Cs-137 ancestry'};
      const row=(name,t)=>[name,fmt(t.primary.mean_keV),sourceStudyError(t.primary.numerical_integration),
        ...(library?[sourceStudyError(t.primary.forward_library_error)]:[]),
        fmt(t.independent_check.mean_keV),sourceStudyError(t.independent_check.numerical_integration)];
      const rows=[];
      for(const item of window.deposited_energy){
        const label=item.associated_cs_source_id?item.family_id+' · Initial Ba-137m linked to '+item.associated_cs_source_id:
          item.family_id??'Total';
        rows.push(row(label,item));
        for(const [name,value] of Object.entries(item.branches||{}))rows.push(row(label+' · '+names[name],value));
      }
      panel.append(node('p','Conditional mean deposited energy and standard errors in keV. A shared step counts once in the group. The total includes correlations between families.','muted'),
        sourceStudyRows(['Source and branch','Primary','Error',...(library?['Library error']:[]),'Second','Error'],rows));
      if(window.deposited_energy.some(t=>t.branches))panel.append(node('p','Branch rows divide the family total by simulated ancestry. Cobalt line names identify photon birth energies. A secondary shower stays with its original branch.','muted'));
    }));
    if(signals?.blocks)voltage.append(sourceStudyVoltageProducts(signals,window.original_trigger_id??null));
    span.textContent=(window.sample_span_ns?'First to last sample · '+window.sample_span_ns.join(' to ')+' ns. ':
      'Overlapping windows use the same original sample. ')+
      'A one-sided sample cannot establish zero or unit probability.';
    if(window.sample_span_ns&&clock?.trigger_times_ns)span.textContent+=' Drift comparison ends at '+clock.trigger_times_ns[report.windows.indexOf(window)]+' ns.';
    const entries=Object.keys(window.features),patterns=[...(pair?.patterns||[])];
    if(pair?.conditional_pair)patterns.push(pair.conditional_pair);
    if(pair?.drifting_parents)patterns.push(...pair.drifting_parents);
    const links=cs?cs.ordered_links.filter(k=>entries.includes(k)):[];
    if(cs?.conditional_pair&&entries.includes(cs.conditional_pair))links.push(cs.conditional_pair);
    if(links.length&&window.sample_span_ns){
      const earlier=report.windows.filter(r=>r.sample_span_ns[1]<window.sample_span_ns[0]);
      span.textContent+=' Earlier windows for Cs-137 links · '+earlier.map(r=>r.original_trigger_id).join(', ')+'.';
    }
    const cesium=cs?[...cs.patterns,...links]:[];
    const familyRows=families.length?['multiple_deposit_families',...families.map(r=>r.alone),
      ...families.map(r=>r.shared),...(window.original_trigger_ids?families.map(r=>r.all_windows):[])]:[];
    const grouped=new Set([...patterns,...cesium,...familyRows,...rateNames,...givenActive]);
    const ordinary=entries.filter(k=>!grouped.has(k));
    const sections=new Map([...rateSections,[familyRows[0],'Source families contributing deposits'],
      [cesium[0],'Cs-137 branches and Ba-137m deposits'],[patterns[0],'Cobalt-60 line contributions to deposits']]);
    if(givenActive.length)sections.set(givenActive[0],'Deposit probability given a positive source rate');
    if(rateNames.length)sections.set(ordinary[0],'All histories');
    for(const name of [...rateNames,...givenActive,...ordinary,...familyRows,...cesium,...patterns]){
      const row=rateStates.get(name)||window.features[name];
      if(sections.has(name)){
        const divider=node('tr'),title=node('th',sections.get(name));
        title.colSpan=header.childElementCount;divider.append(title);body.append(divider);
      }
      const tr=node('tr'),th=node('th',labels[name]||sourceStudyText(name));th.scope='row';tr.append(th);
      for(const lane of [row.primary,row.independent_check]){
        const cell=node('td',sourceStudyNumber(lane.probability));
        if(name===pair?.conditional_pair||name===cs?.conditional_pair){
          const z=lane.log_condition_probability;
          const support=z==null?'No sampled pair':Math.exp(z)?'Pair mass '+sourceStudyNumber(Math.exp(z)):'Log pair mass '+sourceStudyNumber(z);
          cell.append(node('div',support,'muted'));
          if(lane.ancestry_bounds)cell.append(node('div','Ancestry range ['+lane.ancestry_bounds.map(sourceStudyNumber).join(', ')+']','muted'));
        }
        tr.append(cell,node('td',sourceStudyNumber(lane.standard_error)));
        if(library&&lane===row.primary){
          const e=lane.forward_library_error;
          tr.append(node('td',e.standard_error==null?sourceStudyText(e.reason||e.status):String(+e.standard_error.toPrecision(6))));
        }
      }
      tr.append(node('td',sourceStudyText(row.status)));body.append(tr);
    }
  };
  const detail=sourceStudyDetails('Original sample counts and log probabilities',
    box=>box.append(sourceStudySection('All windows',report)));
  pick.onchange=show;area.append(label,span,voltage,table,detail);show();return area;
}
function sourceStudyRows(titles,rows){
  const table=node('table'),head=node('thead'),header=node('tr'),body=node('tbody');
  for(const title of titles){
    const th=node('th',title);th.scope='col';header.append(th);
  }
  head.append(header);table.append(head,body);
  for(const [name,...cells] of rows){
    const tr=node('tr'),th=node('th',String(name));th.scope='row';tr.append(th);
    for(const v of cells)tr.append(node('td',v??'Unavailable'));
    body.append(tr);
  }
  return table;
}
function sourceStudyNumber(x){return x==null?'Unavailable':String(+x.toPrecision(6));}
function sourceStudyError(e){
  return e?.standard_error==null?sourceStudyText(e?.reason||e?.status):sourceStudyNumber(e.standard_error);
}
function sourceStudyRateCovariance(label,source){
  return sourceStudyDetails(label+' · Position and distance correlations',panel=>{
    const fmt=sourceStudyNumber,share=source.unit==='parent_activity_fraction';
    const unit=share?'fraction':source.unit==='activity_Bq'?'Bq':'photons/s';
    const rows=Object.entries(source.spatial_covariance);
    const lib=rows.some(([,r])=>r.forward_library_error);
    panel.append(node('p','Covariances and their standard errors use '+unit+' × mm. Correlation is dimensionless and undefined for a fixed coordinate. Each integration uses the full joint distribution.','muted'),
      sourceStudyRows(['Axis','Covariance','Error','Correlation','Second covariance','Error','Correlation',...(lib?['Library error']:[])],
        rows.map(([name,r])=>[sourceStudyText(name),fmt(r.primary.covariance),sourceStudyError(r.numerical_integration),
          fmt(r.primary.correlation),fmt(r.independent_check?.covariance),r.independent_error?sourceStudyError(r.independent_error):'Unavailable',
          fmt(r.independent_check?.correlation),...(lib?[sourceStudyError(r.forward_library_error)]:[])])));
  });
}
function sourceStudyActivitySpread(model){
  return sourceStudyDetails('Position and distance uncertainty by parent activity',panel=>{
    const fmt=sourceStudyNumber,s=model.spatial_spread,lib=!!s.position.within.forward_library_error;
    const parts=[],centres=[];
    for(const axis of ['position','distance']){
      for(const [key,title] of [['within','Within vectors'],['between','Between centres']]){
        const v=s[axis][key];
        parts.push([sourceStudyText(axis),title,fmt(v.primary_mm2),sourceStudyError(v.numerical_integration),
          fmt(v.independent_check_mm2),v.independent_error?sourceStudyError(v.independent_error):'Unavailable',
          ...(lib?[sourceStudyError(v.forward_library_error)]:[])]);
      }
    }
    for(const row of s.conditional){
      for(const [lane,label] of [['primary','Primary'],['independent_check','Second']]){
        const v=row[lane];
        if(v)centres.push([row.value.join(', '),label,fmt(v.probability),v.source_position_mm.map(fmt).join(', '),
          fmt(Math.sqrt(v.position_variance_mm2)),fmt(v.source_distance_mm),fmt(Math.sqrt(v.distance_variance_mm2))]);
      }
    }
    panel.append(node('p','The two contributions add to the total variance in mm². Position uses all three coordinates. Distance uses the mean radius. Errors refer to the estimated contributions.','muted'),
      sourceStudyRows(['Quantity','Contribution','Primary (mm²)','Error','Second (mm²)','Error',...(lib?['Library error']:[])],parts),
      node('p','Each row pools external photon settings for one complete parent vector. The main position estimate averages over every vector.','muted'),
      sourceStudyRows([model.family_ids.join(', ')+' (Bq)','Integration','Probability','Mean XYZ (mm)',
        'Position RMS (mm)','Mean distance (mm)','Distance SD (mm)'],centres));
  });
}
function sourceStudyActiveLabel(r){
  if(r.parent_family_id)return r.parent_family_id+' · '+sourceLabel(r.parent_isotope);
  return r.isotope_id?sourceLabel(r.isotope_id):r.photon_family_id?r.photon_family_id+' · '+r.energy_keV+' keV photons':null;
}
function sourceStudyRateChoices(choices,components){
  return sourceStudyDetails('Compare complete rate vectors',panel=>{
    const rates=new Map(components.map(c=>[c.id,c])),fmt=sourceStudyNumber;
    for(const [key,model] of Object.entries(choices)){
      const whole=key==='complete_rates',v=model.vectors,top=model.reference_index;
      const isotope=sourceStudyActiveLabel(model);
      const name=i=>isotope?(i?'Present':'Absent'):v[i].component_ids.join(' + ');
      const reference=name(top),members=new Set(model.credible_set?.values||[]);
      const library=model.contrasts.some(p=>p.forward_library_error);
      const rows=v.map((row,i)=>{
        const c=rates.get(row.component_ids[0]),other=Math.exp(row.independent_log_probability);
        const parents=c.source_activities_Bq.map(r=>r.source_id+' '+r.activity_Bq+' Bq');
        const photons=whole?c.photon_rates.map(r=>r.source_id+' '+r.emitted_photons_per_second+' photons/s at '+r.energy_keV+' keV'):[];
        return [name(i),isotope?row.component_ids.join(', '):[...parents,...photons].join(', '),fmt(row.prior_mass),fmt(row.probability),
          other?fmt(other):'log p = '+fmt(row.independent_log_probability),...(whole?[members.has(name(i))?'In':'Out']:[])];
      });
      panel.append(node('h5',isotope?isotope+' · positive rate':whole?'Declared rates':'Parent activities after summing external photon rates'),
        sourceStudyRows([...(isotope?['State','Grid IDs']:['Grid IDs','Physical rates']),'Prior','Primary','Second',...(whole?['Credible set']:[])],rows),
        node('p',model.competing_indices.length?
          'The primary mode '+reference+' remains unresolved against '+model.competing_indices.map(name).join(', ')+'.':
          'Both integrations distinguish '+reference+' on these fixed libraries.'));
      const pairs=model.contrasts.map(p=>[name(p.alternative_index),fmt(p.prior_log_odds),fmt(p.primary_log_odds),
        sourceStudyError(p.numerical_integration),fmt(p.check_log_odds),sourceStudyError(p.independent_error),
        ...(library?[sourceStudyError(p.forward_library_error)]:[]),p.separated?'Separated':'Unresolved']);
      panel.append(sourceStudyRows(['Alternative','Prior log odds','Primary log odds','Error','Second log odds','Error',
        ...(library?['Library error']:[]),'Fixed libraries'],pairs));
      if(model.locations)panel.append(sourceStudyConditionalPosition('Position with and without '+isotope+' background',model.locations));
    }
    panel.append(node('p','Log odds compare the primary mode with each alternative. Positive values favour the mode. The prior precedes anchor selection. The two integrations use the same observation. Library errors are separate from numerical separation.','muted'));
  });
}
function sourceStudyJointChoice(title,choice,format){
  const fmt=sourceStudyNumber,ref=choice.vectors[choice.reference_index];
  const result=choice.competing_indices.length?'Undecided':format(ref.value);
  return sourceStudyDetails(title+' · '+result,panel=>{
    const lib=choice.contrasts.some(r=>r.forward_library_error);
    panel.append(node('p','Reference '+format(ref.value)+' · Probability '+fmt(ref.probability)+
      ' · Second '+fmt(Math.exp(ref.independent_log_probability))),
      node('p','Each alternative combines the photon backgrounds at that location and parent activity. Log odds compare the reference to each alternative on the same original draws. Numerical separation uses both integrations with the libraries held fixed.','muted'),
      sourceStudyRows(['Alternative','Probability','Second','Log odds','Error','Second log odds','Error',...(lib?['Library error']:[]),'Comparison'],
        choice.contrasts.map(p=>{
          const r=choice.vectors[p.alternative_index];
          return [format(r.value),fmt(r.probability),fmt(Math.exp(r.independent_log_probability)),
            fmt(p.primary_log_odds),sourceStudyError(p.numerical_integration),fmt(p.check_log_odds),
            sourceStudyError(p.independent_error),...(lib?[sourceStudyError(p.forward_library_error)]:[]),
            p.separated?'Separated':'Competing'];
        })));
  });
}
function sourceStudyConditionalPosition(title,locations,states=['Absent','Present']){
  return sourceStudyDetails(title,panel=>{
    const [absent,present]=states;
    if(!locations.present_minus_absent){
      panel.append(node('p',sourceStudyText(locations.status)));return;
    }
    const fmt=sourceStudyNumber,off=locations.absent,on=locations.present;
    const lib=!!off.means.x.forward_library_error;
    const rows=[];
    for(const [name,axes] of [[absent,off.means],[present,on.means],['Second state minus first',locations.present_minus_absent]]){
      for(const axis of ['x','y','z','distance']){
        const a=axes[axis];
        rows.push([name,axis,fmt(a.primary_mm),sourceStudyError(a.numerical_integration),
          fmt(a.independent_mm),sourceStudyError(a.independent_error),...(lib?[sourceStudyError(a.forward_library_error)]:[])]);
      }
    }
    panel.append(node('p','The difference compares the second state with the first within each integration. Both states use the same original draws and selection weights. All coordinate and distance estimates and their numerical errors are in mm.','muted'),
      sourceStudyRows(['State','Axis','Primary','Error','Second','Error',...(lib?['Library error']:[])],rows),
      sourceStudyRows(['Candidate','XYZ (mm)',absent,present,absent+' · second',present+' · second'],
        off.positions.map((p,i)=>[p.id,p.source_mm.join(', '),fmt(p.probability),fmt(on.positions[i].probability),
          fmt(Math.exp(p.independent_log_probability)),fmt(Math.exp(on.positions[i].independent_log_probability))])));
    const regions=[off,on].flatMap((m,i)=>{
      const u=m.uncertainty,d=u.distance_interval_mm;
      const bounds=[['Positions',u.position_set,u.position_set.values.join(', ')],
        ['Distance set (mm)',u.distance_set_mm,u.distance_set_mm.values.map(fmt).join(', ')],
        ['Central range (mm)',d,fmt(d.lower_mm)+' to '+fmt(d.upper_mm)]];
      return bounds.map(([name,r,values])=>[states[i],name,values,fmt(r.mass),sourceStudyError(r.numerical_integration),
        fmt(r.independent_integration?.original_region_mass),sourceStudyError(r.independent_error),
        ...(lib?[sourceStudyError(r.forward_library_error)]:[])]);
    });
    panel.append(node('p','Posterior distance standard deviations in mm · '+states.map((s,i)=>
      s+' '+fmt([off,on][i].uncertainty.distance_sd_mm)).join(' · ')+'. Both integrations measure the mass of the same primary region.','muted'),
      sourceStudyRows(['State','Region','Support','Mass','Error','Second mass','Error',...(lib?['Library error']:[])],regions));
  });
}
function sourceStudyActivityEvidence(model){
  return sourceStudyDetails('How selection and readout change the activity probabilities',box=>{
    const pick=node('select'),label=node('label','Position '),panel=node('section');
    const sites=model.position_marginal_update?[model.position_marginal_update,...model.updates_by_position]:model.updates_by_position;
    for(const row of sites)pick.append(node('option',row.position_id??'All positions combined'));
    label.append(pick);
    box.append(label,node('p','Activities in Bq follow '+model.family_ids.join(', ')+
      '. Each row sums over external photon rates. The combined result weights positions by the selected prior at acceptance and by their posterior after readout.','muted'),panel);
    const fmt=sourceStudyNumber,se=sourceStudyError;
    const show=()=>{
      const site=sites[pick.selectedIndex],vectors=site.vectors;
      const lib=!!vectors[0].selection.forward_library_error;
      const name=r=>'('+r.value.join(', ')+')';
      const mass=z=>Math.exp(z)>0?fmt(Math.exp(z)):'log p = '+fmt(z);
      panel.replaceChildren(sourceStudyRows(['Parent activities (Bq)','Before selection','After selection','After readout'],
        vectors.map(r=>[name(r),fmt(r.prior_mass),mass(r.selected_log_probability),mass(r.posterior_log_probability)])),
        node('p','Minimum effective sample size across selection terms · '+fmt(site.primary_min_selection_ess)+
          ' and '+fmt(site.check_min_selection_ess)+'. Errors are on the natural log scale.','muted'));
      const rows=[];
      for(const v of vectors){
        for(const [key,title] of [['selection','Selection'],['readout','Readout']]){
          const e=v[key];
          rows.push([name(v),title,fmt(e.log_change),se(e.numerical_integration),fmt(e.independent_log_change),
            se(e.independent_error),...(lib?[se(e.forward_library_error)]:[]),e.qualified?'Agreement':'Unresolved']);
        }
      }
      panel.append(sourceStudyRows(['Parent activities (Bq)','Stage','Log change','Numerical error','Second change',
        'Second error',...(lib?['Library error']:[]),'Integrations'],rows));
      for(const [key,title] of [['position_set','Position'],['distance_set_mm','Distance (mm)']]){
        if(!vectors[0][key])continue;
        panel.append(sourceStudyDetails(title+' and parent activities after selection and readout',body=>{
          const items=vectors.flatMap(v=>v[key].map(cell=>{
            const e=cell.readout;
            return [cell.coordinate,name(v),mass(cell.selected_log_probability),mass(cell.posterior_log_probability),
              fmt(e.log_change),se(e.numerical_integration),fmt(e.independent_log_change),se(e.independent_error),
              ...(lib?[se(e.forward_library_error)]:[]),e.qualified?'Agreement':'Unresolved'];
          }));
          body.append(sourceStudyRows([title,'Activities (Bq)','After selection','After readout','Log change','Error',
            'Second change','Error',...(lib?['Library error']:[]),'Integrations'],items));
        }));
      }
    };
    pick.onchange=show;show();
  });
}
function sourceStudyOdds(evidence,label,reference,lib){
  return sourceStudyDetails('Compare '+reference+' with each alternative',box=>{
    box.append(node('p','Positive log odds favour the reference. The observation change is the posterior log odds minus the prior log odds. Errors apply to both the change and the posterior log odds.'));
    const errors=lib?.distance_errors||[];
    const byRadius=new Map(errors.map(r=>[r.distance_mm,r.log_odds_error]));
    const byPosition=new Map(errors.flatMap(r=>r.positions.map(p=>[p.id,p.log_odds_error])));
    const error=c=>c.alternative_id!=null?byPosition.get(c.alternative_id):byRadius.get(c.alternative_mm);
    const pairs=evidence.contrasts.map(c=>[c.alternative_id??c.alternative_mm,
      ...[c.prior_log_odds,c.observation_log_change,c.primary_log_odds,c.primary_mcse,c.check_log_odds,c.check_mcse].map(sourceStudyNumber),
      ...(lib?[sourceStudyError(error(c)||{reason:lib.reason||'unavailable'})]:[]),c.separated?'Yes':'No']);
    box.append(sourceStudyRows([label,'Prior log odds','Observation change','Posterior log odds','Numerical error',
      'Second log odds','Second error',...(lib?['Library error']:[]),lib?'Resolved on fixed libraries':'Resolved'],pairs));
    if(lib)box.append(node('p','A shared simulation history contributes once to the difference of the two log probabilities. Library error is separate from integration error.','muted'));
    if(evidence.independent_streams)box.append(sourceStudySection('Paired log errors and original stream counts',evidence));
  });
}
function sourceStudyDistanceEvidence(report,evidence){
  const area=node('section'),radius=evidence.reference_mm;
  area.append(node('h5','Distance evidence'));
  if(evidence.status==='fixed'){
    area.append(node('p','All positions are '+radius+' mm from the crystal centre. This design gives no distance choice.'));
    return area;
  }
  const lib=report.forward_library_error,fmt=sourceStudyNumber,se=sourceStudyError;
  const comparison=evidence.status==='separated'?
    'Both integrations distinguish '+radius+' mm from each alternative on the declared grid.':
    'The integrations do not resolve one preferred radius on the declared grid.';
  area.append(node('p',comparison+' The numerical comparison holds the forward libraries fixed.'));
  const rows=report.distance_distribution.map((r,i)=>{
    const a=evidence.primary[i],b=evidence.independent_check[i],base=Math.log(r.prior_mass);
    return [r.distance_mm,r.ids.join(', '),fmt(r.prior_mass),fmt(r.probability),fmt(a.log_probability-base),
      se(a.log_probability_error),fmt(b.log_probability-base),se(b.log_probability_error),
      ...(lib?[se(lib.distance_errors?.[i]?.log_probability_error||lib)]:[])];
  });
  area.append(sourceStudyRows(['Radius (mm)','Positions','Prior','Posterior','Log change','Numerical error',
    'Second log change','Second error',...(lib?['Library error']:[])],rows),
    node('p','Positions at the same distance are pooled. Errors refer to the natural logarithm of posterior divided by prior probability.','muted'));
  area.append(sourceStudyOdds(evidence,'Alternative (mm)',radius+' mm',lib));
  return area;
}
function sourceStudyRadiusSpread(report){
  return sourceStudyDetails('Position uncertainty at equal and different distances',panel=>{
    const fmt=sourceStudyNumber,spread=report.uncertainty.position_spread,rows=[],tied=[];
    for(const [label,r] of [['Primary',spread.primary],['Second',spread.independent_check]]){
      if(!r)continue;
      const within=Math.sqrt(r.within_distance_mm2),between=Math.sqrt(r.between_centres_mm2);
      rows.push([label,fmt(within),fmt(between),fmt(Math.hypot(within,between)),fmt(Math.sqrt(r.distance_variance_mm2)),
        r.position_distance_covariance_mm2.map(fmt).join(', ')]);
      for(const d of r.tied_distances)tied.push([label,d.distance_mm,d.position_ids.join(', '),fmt(d.probability),
        d.mean_mm.map(fmt).join(', '),fmt(d.position_rms_mm)]);
    }
    panel.append(node('p','The squared position spread equals the sum of the squared spreads within each radius and between the corresponding centres, weighted by radius probability. A known distance can leave several directions possible. These are posterior spreads. Integration errors are listed separately.','muted'),
      sourceStudyRows(['Integration','Within radii (mm)','Between centres (mm)','Total position RMS (mm)','Distance SD (mm)','X, Y, Z covariance with distance (mm²)'],rows));
    if(tied.length)panel.append(sourceStudyRows(['Integration','Radius (mm)','Position IDs','Mass','Conditional mean XYZ (mm)','Position RMS (mm)'],tied),
      node('p','The conditional mean may lie inside the radius. The radius itself uses the original positions.','muted'));
  });
}
function sourceStudyCovariance(first,library){
  return sourceStudyDetails('Correlations between coordinate and distance errors',panel=>{
    panel.append(node('p','Each row pairs errors in two reported means. Numerical errors hold the forward library fixed. The library estimate uses the primary integration.','muted'));
    const pairs=[];
    for(const [name,lane] of [['Primary',first],['Second',first.mean_comparison],['Library',library]]){
      for(const pair of lane?.mean_covariance||[]){
        const value=pair.covariance_mm2!=null?sourceStudyNumber(pair.covariance_mm2):
          pair.sign?(pair.sign<0?'−':'')+'exp('+sourceStudyNumber(pair.ln_abs_covariance_mm2)+')':sourceStudyText(pair.status);
        pairs.push([pair.axes.join(' / '),name,value,sourceStudyNumber(pair.correlation)]);
      }
    }
    panel.append(sourceStudyRows(['Pair','Source of error','Covariance (mm²)','Correlation'],pairs),
      node('p','Fixed coordinates have zero covariance and no correlation coefficient. Posterior spread across possible sources is shown separately.','muted'));
  });
}
function sourceStudyIncidentEnergy(paths){
  return sourceStudyDetails('Photon energy balance',panel=>{
    const fmt=sourceStudyNumber,rows=[];
    const components={incident_keV:'Emitted',active_deposited_keV:'Deposited in Ge',
      passive_deposited_keV:'Passive recoil',outgoing_keV:'Escaping photon'};
    const groups=paths.events.map(e=>[e.original_trigger_id,e.energy]);
    if(paths.group_energy?.primary)groups.unshift(['Whole group',paths.group_energy]);
    let residual=0;
    for(const [id,report] of groups){
      for(const [key,title] of Object.entries(components)){
        for(const [lane,name] of [['primary','Primary'],['independent_check','Second']]){
          const t=report[lane].components[key];
          residual=Math.max(residual,report[lane].max_abs_node_residual_keV);
          rows.push([id,title,name,fmt(t.after_selection),fmt(t.selection_sd),sourceStudyError(t.selection_error),
            fmt(t.after_readout),fmt(t.readout_sd),sourceStudyError(t.readout_error),fmt(t.change),sourceStudyError(t.change_error)]);
        }
      }
    }
    panel.append(node('p','All values are in keV. Spread is the standard deviation across modeled paths and source locations. Error measures numerical sampling of the mean or its change on paired draws. The group shares one source location.','muted'),
      sourceStudyRows(['Trigger','Energy','Integration','Selected mean','Spread','Error','Readout mean','Spread','Error','Change','Paired error'],rows),
      node('p','The deposited, passive and escaping terms account for the emitted energy. Largest absolute residual in the saved node ledgers · '+fmt(residual)+' keV.','muted'));
  });
}
function sourceStudyIncidence(paths){
  return sourceStudyDetails('Incidence, absorption and escape',panel=>{
    const rows=[],fmt=sourceStudyNumber;
    const names={direct:'Direct',G4_Al:'Aluminium',G4_AIR:'Air',absorption:'Absorption',escape:'Escape'};
    const table=data=>sourceStudyRows(['Original trigger','Path','Integration','After selection','After readout','Change','Error of change','Numerical evidence'],data);
    function append(id,title,item,output=rows){
      for(const [key,label] of [['primary','Primary'],['independent_check','Second']]){
        const r=item[key];
        const prob=(p,logs)=>p==null?'log p = '+fmt(logs[0]):fmt(p);
        output.push([id,title,label,prob(r.after_selection,r.selection_log_masses),prob(r.after_readout,r.readout_log_masses),
          fmt(r.change),sourceStudyError(r.change_error),sourceStudyText(item.status)]);
      }
    }
    append('Whole group','At least one passive scatter',paths.at_least_one_passive);
    append('Whole group','At least one escape',paths.at_least_one_escape);
    const both=paths.passive_and_escape;
    if(both)append('Whole group','Passive scattering and escape',both);
    for(const e of paths.events){
      for(const [k,item] of Object.entries({...e.paths,...e.terminals}))append(e.original_trigger_id,names[k],item);
    }
    panel.append(node('p',paths.scope),node('p','Group probabilities combine events at one position before averaging over positions. The change is readout minus selection. The errors use paired original draws.','muted'),
      sourceStudyRows(['Emitted energy (keV)','Mass per emitted photon'],paths.emitted_lines.map(l=>[String(l.incident_keV),fmt(l.mass)])),
      table(rows),sourceStudyDetails('Joint incidence and terminal probabilities',box=>{
        const joint=[];
        for(const e of paths.events)for(const c of e.joint){
          append(e.original_trigger_id,names[c.family]+' → '+names[c.terminal],c.estimate,joint);
        }
        box.append(table(joint));
      }));
    if(paths.events[0]?.energy)panel.append(sourceStudyIncidentEnergy(paths));
    if(paths.group_paths)panel.append(sourceStudyDetails('Which photons scatter and escape?',box=>{
      const joint=[],labels={
        direct_absorbed:'All direct and absorbed',
        passive_only:'Passive scattering without escape',
        escape_only:'Escape without passive scattering',
        distinct_photons_only:'Both, only on separate photons',
        same_photon:'Both on at least one photon'
      };
      for(const [key,label] of Object.entries(labels)){
        if(paths.group_paths[key])append('Whole group',label,paths.group_paths[key],joint);
      }
      box.append(node('p','Each group belongs to one row in the isolated-photon model. A photon that both scatters in passive material and escapes puts the group in the final row, even if other photons also scatter or escape.','muted'),table(joint));
      const share=both?.same_given_both;
      if(share){
        const data=[];
        box.append(node('h5','Same photon given both processes'),
          node('p','The denominator includes every group with both processes. Log odds compare a shared photon with separate photons only. The change uses paired draws across positions. '+sourceStudyText(share.status)+'.','muted'));
        for(const [label,r] of [['Primary',share.primary],['Second',share.independent_check]]){
          if(r.one_sided_position_ids){
            box.append(node('p',label+' · one-sided support at '+r.one_sided_position_ids.join(', ')+'.'));
            continue;
          }
          for(const [name,e] of [['After selection',r.selection],['After readout',r.readout],['Change',r.change]]){
            const value=e.probability==null&&e.log_probability!=null?'log p = '+fmt(e.log_probability):fmt(e.probability);
            data.push([label,name,value,sourceStudyError(e.probability_error),fmt(e.log_odds),sourceStudyError(e.odds_error)]);
          }
        }
        if(data.length)box.append(sourceStudyRows(['Integration','Stage','Probability','Error','Log odds','Error'],data));
      }
      if(both?.locations)box.append(sourceStudyConditionalPosition('Position when both processes occur',both.locations,
        ['At most one process','Both processes']));
      if(both?.photon_locations)box.append(sourceStudyConditionalPosition('Position given both processes',both.photon_locations,
        ['Separate photons only','At least one shared photon']));
    }));
    const passive=paths.at_least_one_passive.locations,escape=paths.at_least_one_escape.locations;
    if(passive)panel.append(sourceStudyConditionalPosition('Position by incidence across the group',passive,
      ['All direct','At least one passive scatter']));
    if(escape)panel.append(sourceStudyConditionalPosition('Position by terminal outcome across the group',escape,
      ['All absorbed','At least one escape']));
    if(paths.emitted_lines.length>1)panel.append(sourceStudyDetails('Emission lines and paths',box=>{
      const lines=[],joint=[];
      if(paths.group_lines){
        const group=[],mixed=paths.group_lines.mixed;
        for(const r of paths.group_lines.uniform)append('Whole group','All '+r.incident_keV+' keV',r.estimate,group);
        append('Whole group','Two or more different lines',mixed,group);
        box.append(node('p','The emission energies can coincide even for photons from independent decays. These probabilities combine all original triggers at one source position.'),
          table(group),sourceStudyConditionalPosition('Location by emission lines across all triggers',mixed.locations,
            ['One common line','Several lines']));
      }
      for(const e of paths.events)for(const line of e.lines){
        const label=line.incident_keV+' keV';
        append(e.original_trigger_id,label,line.estimate,lines);
        for(const c of line.joint)append(e.original_trigger_id,label+' · '+names[c.family]+' → '+names[c.terminal],c.estimate,joint);
      }
      box.append(node('p','Each line sums its six paths. Joint probabilities sum to one across all lines and paths for each trigger. Photon fractions do not give isotope activities.'),
        table(lines),sourceStudyDetails('Joint line and path probabilities',part=>part.append(table(joint))));
    }));
    panel.append(sourceStudyDetails('Individual probability errors and sampling support',box=>box.append(sourceStudySection('Path evidence',paths))));
  });
}
function sourceStudyTriggerContrasts(checks,components){
  return sourceStudyDetails('Evidence from each original trigger',panel=>{
    const ref=checks.contrast_reference_id,fmt=sourceStudyNumber;
    if(components){
      const rows=[];
      for(const [label,items] of [['Primary',components.primary],['Second',components.independent_check]]){
        for(const item of items||[]){
          const data=['x','y','z','distance'].map(name=>{
            const e=item.coordinates[name];
            if(e.status==='constant_on_declared_support')return 'Fixed';
            const se=e.mcse_mm==null?sourceStudyText(e.status):fmt(e.mcse_mm);
            return e.variance_fraction==null?se:se+' · '+fmt(e.variance_fraction*100)+'%';
          });
          rows.push([label,item.original_trigger_id,item.draw_count,...data]);
        }
      }
      panel.append(node('h5','Numerical error by trigger'),
        node('p','Each entry gives a standard error in mm and its share of the numerical variance of the mean. The variance shares add across independent draw streams. The position and distance estimates use the complete group.','muted'),
        sourceStudyRows(['Integration','Original trigger','Draws','X','Y','Z','Distance'],rows));
    }
    panel.append(node('p','The first declared position '+ref+' is the reference. Each row compares it with an alternative before the position prior. Subtract the selection difference from the numerator difference to obtain the log evidence. Positive evidence favors the reference. Both integrations keep every original trigger.','muted'));
    for(const pair of checks.contrasts){
      if(!pair.primary_events)continue;
      const rows=[];
      for(const [label,events,total,se] of [
        ['Primary',pair.primary_events,pair.primary_log_difference,pair.primary_mcse],
        ['Second',pair.check_events,pair.check_log_difference,pair.check_mcse]]){
        for(const r of events)rows.push([label,r.original_trigger_id,fmt(r.log_numerator_difference),
          fmt(r.log_selection_difference),fmt(r.log_difference),sourceStudyError(r.paired_error)]);
        rows.push([label,'All triggers','—','—',fmt(total),fmt(se)]);
      }
      panel.append(node('h5',ref+' compared with '+pair.source_ids[1]),
        sourceStudyRows(['Integration','Original trigger','Log numerator','Log selection','Log evidence','Paired error'],rows));
    }
  });
}
function sourceStudyFiniteResult(saved){
  const section=node('section'),report=saved.summary,u=report.uncertainty;
  const masses=[];
  const joint=saved.kind==='gegi_joint_population_source_position_v1';
  const known=saved.inputs.known_position;
  const families=[report.family_id,...(saved.inputs.co_located_sources||[]).map(s=>s.family_id)];
  section.append(node('h4',(joint?'Joint readout · '+families.join(', '):'Finite source model')+' · original triggers '+report.original_ids.join(', ')));
  if(joint){
    section.append(node('p',known?
      'Coordinates and distance are supplied by the known geometry. '+
        (known.credible_mass?'Requested credible probability '+known.credible_mass+'.':'The saved rate model is fixed for this study.'):
      'Every row uses the same observed sample group. The other source locations stay fixed. Each position uses its own forward library.'));
    const table=node('table'),head=node('thead'),columns=node('tr'),body=node('tbody');
    for(const title of ['Position (mm)','Distance (mm)','Calculation','Populations','Known log ratio','Numerical standard error','Status']){
      const th=node('th',title);th.scope='col';columns.append(th);
    }
    head.append(columns);table.append(head,body);
    for(const h of saved.hypotheses){
      for(const lane of ['primary','independent_check']){
        const r=h[lane],tr=node('tr'),th=node('th',h.source.id+' ('+h.source.source_mm.join(', ')+')');
        th.scope='row';tr.append(th);
        const status=r.binding.unavailable_reason||r.issues.map(sourceStudyText).join(', ')||sourceStudyText(r.status);
        for(const x of [h.distance_from_crystal_center_mm,lane,r.population_count,r.log_ratio,r.mcse,status]){
          tr.append(node('td',sourceStudyText(x)));
        }
        body.append(tr);
      }
    }
    if(known&&!known.credible_mass){
      const rates=[];
      for(const lane of ['primary','independent_check']){
        const run=saved.hypotheses[0][lane],law=run.rates;
        const targets=new Map([...(law?.nuclei||[]),...(law?.photons||[])].map(x=>[x.source_id,x]));
        for(const p of run.physical_sources||[]){
          const photons=p.unit==='emitted_photons_per_second',unit=photons?' photons/s':' Bq';
          const value=targets.get(p.id)?.[p.unit]??p.baseline_rate;
          const physical=photons&&law?.external_prior?law.external_prior.components.map(c=>{
            const scale=c.photon_rate_scales.find(s=>s.source_id===p.id).scale;
            return sourceStudyNumber(p.baseline_rate*scale)+unit+' (mass '+sourceStudyNumber(c.mass)+')';
          }).join(' · '):sourceStudyNumber(value)+unit;
          rates.push([sourceStudyText(lane),p.id,sourceLabel(p.source_id),p.source_mm.join(', '),physical]);
        }
      }
      if(rates.length)section.append(sourceStudyRows(['Integration','Family','Source','World XYZ (mm)','Supplied rate model'],rates));
    }
    const detail=sourceStudyDetails('Libraries, joint populations and unknown bounds',
      box=>box.append(sourceStudySection('Saved results by position',saved.hypotheses)));
    section.append(table,detail);
  }
  if(['conditional_finite_source_only','conditional_joint_population_position_only'].includes(report.status)){
    section.append(node('p','Mean position in world coordinates: ('+report.source_position_mm.join(', ')+') mm. '+
      'Mean distance to the crystal centre: '+report.source_distance_mm+' mm. Distance standard deviation: '+u.distance_sd_mm+' mm.'),
      node('p','Requested probability: '+u.credible_mass+'. Position set: '+u.position_set.values.join(', ')+
        ' (mass '+u.position_set.mass+'). Distance set: '+u.distance_set_mm.values.join(', ')+' mm (mass '+u.distance_set_mm.mass+').'),
      node('p','The mean can lie between the declared positions. The sets contain only the listed positions and distances.','muted'));
    if(u.distance_interval_mm){
      const d=u.distance_interval_mm;
      section.append(node('p','Central distance interval ['+d.lower_mm+', '+d.upper_mm+'] mm contains probability '+d.mass+
        ' on the declared radii. The lower and upper omitted masses are '+d.lower_tail_mass+' and '+d.upper_tail_mass+
        '. No probability is interpolated between radii.'));
    }
    if(u.numerical_integration){
      const err=u.numerical_integration;
      for(const [key,title] of [['position_set','Position'],['distance_set_mm','Distance'],['distance_interval_mm','Central distance interval']]){
        const primary=err.region_mass_errors?.[key],lib=report.forward_library_error;
        if(primary)masses.push([title,primary.mass,primary,lib?.region_mass_errors?.[key]||lib,
          u[key].independent_integration,x=>x+(key==='position_set'?'':' mm')]);
      }
      const means=err.mean_comparison?.coordinates;
      const meanError=e=>e.mcse_mm==null?sourceStudyText(e.status):e.status==='constant_on_declared_support'?'Fixed':sourceStudyNumber(e.mcse_mm);
      section.append(node('h5','Numerical error of the reported means'));
      if(means){
        const rows=['x','y','z','distance'].map(k=>{
          const r=means[k];
          return [k,sourceStudyNumber(r.primary_mm),meanError(err.coordinates[k]),sourceStudyNumber(r.independent_mm),
            meanError(r.independent_error),sourceStudyNumber(r.difference_mm),sourceStudyNumber(r.difference_mcse_mm)];
        });
        section.append(sourceStudyRows(['Quantity (mm)','Primary mean','Error','Second mean','Second error',
          'Second minus primary','Error of difference'],rows));
      }else{
        section.append(node('p',['x','y','z','distance'].map(k=>k+' '+meanError(err.coordinates[k])).join(' · ')+' (mm)'));
        if(err.mean_comparison)section.append(node('p','A probability in the second integration is too small to represent. Its mean is unavailable.'));
      }
      section.append(node('p',err.scope,'muted'));
      if(err.mean_covariance)section.append(sourceStudyCovariance(err,report.forward_library_error));
    }
    if(report.unresolved_pairs.length)section.append(node('p','Unresolved likelihood differences before applying the position prior · '+
      report.unresolved_pairs.map(pair=>pair.join(' / ')).join(', ')+'.'));
    const distanceEvidence=u.numerical_integration?.distance_comparison;
    const positionErrors=lane=>new Map((lane||[]).flatMap(r=>r.positions.map(p=>[p.id,p.log_probability_error])));
    const numerical=positionErrors(distanceEvidence?.primary),library=positionErrors(report.forward_library_error?.distance_errors);
    const titles=['Position','World XYZ (mm)','Distance (mm)','Prior','Posterior','Log change',
      ...(numerical.size?['Numerical error']:[]),...(library.size?['Library error']:[])];
    const positions=saved.positions.map(p=>[p.id,p.source_mm.join(', '),p.distance_mm,p.prior_mass,p.probability,
      p.log_probability_change??(p.prior_mass>0?p.log_probability-Math.log(p.prior_mass):null),
      ...(numerical.size?[sourceStudyError(numerical.get(p.id))]:[]),...(library.size?[sourceStudyError(library.get(p.id))]:[])]);
    if(!distanceEvidence&&report.distance_distribution.length<saved.positions.length){
      for(const r of report.distance_distribution){
        if(r.prior_mass!=null)positions.push(['Radius total',r.ids.join(', '),r.distance_mm,r.prior_mass,r.probability,r.log_probability_change]);
      }
    }
    section.append(node('h5','Probability at each position'),sourceStudyRows(titles,positions),
      node('p','Log change compares posterior probability with the declared conditional prior using natural logarithms. Positive values mean the observation increased support. Errors refer to this change.','muted'),
      sourceStudyDetails('Position records, covariance and distance probabilities',box=>box.append(
        sourceStudySection('Original positions',saved.positions),
        sourceStudySection('Position covariance (mm²) and distance probabilities',{covariance:u.position_covariance_mm2,distances:report.distance_distribution}))));
    const choice=report.position_comparison;
    if(choice){
      const label=choice.status==='separated'?
        'Both integrations distinguish '+choice.reference_id+' from each alternative under the declared prior.':
        'The leading position '+choice.reference_id+' remains unresolved against '+choice.competing_ids.join(', ')+'.';
      section.append(node('p',label),sourceStudyOdds(choice,'Alternative position',choice.reference_id,report.forward_library_error));
    }
    if(distanceEvidence)section.append(sourceStudyDistanceEvidence(report,distanceEvidence));
    if(u.position_spread)section.append(sourceStudyRadiusSpread(report));
    if(saved.checks?.contrast_reference_id!=null)section.append(sourceStudyTriggerContrasts(saved.checks,u.numerical_integration?.mean_comparison?.trigger_components));
    if(report.incident_paths)section.append(sourceStudyIncidence(report.incident_paths));
  }else if(report.reasons.length){
    section.append(node('p',(known?'Rate evidence unavailable. ':'Position, distance and uncertainty unavailable. ')+report.reasons.map(r=>sourceStudyText(r)).join('. ')+'.'));
  }
  if(report.deposit_coincidences)section.append(sourceStudyDepositCoincidences(report.deposit_coincidences));
  if(report.forward_library_error){
    const lib=report.forward_library_error;
    section.append(node('h5','Forward-library sampling error'));
    if(lib.reason)section.append(node('p',sourceStudyText(lib.reason)));
    else if(known)section.append(node('p',lib.scope,'muted'));
    else section.append(node('p',['x','y','z','distance'].map(k=>{
      const e=lib.coordinates[k];
      return k+' '+(e.mcse_mm==null?sourceStudyText(e.status):e.mcse_mm+' mm');
    }).join(' · ')),node('p',lib.scope,'muted'));
  }
  if(report.joint_strength){
    const strength=report.joint_strength;
    section.append(node('h5',known?'Source strength at the supplied location':'Source strength and distance'));
    if(saved.hypotheses?.some(h=>h.primary.rate_marginal?.inactive_support||h.independent_check.rate_marginal?.inactive_support)){
      const support=[];
      for(const h of saved.hypotheses)for(const lane of ['primary','independent_check']){
        const model=h[lane].rate_marginal;
        for(const r of model?.inactive_support||[]){
          support.push([h.source.id,sourceStudyText(lane),r.id,r.inactive_sources.join(', '),sourceStudyText(r.count_basis),
            r.compatible_rows+' / '+model.population_count,r.positive_numerator_rows,r.positive_selection_rows]);
        }
      }
      if(support.length)section.append(node('h5','Sample support at zero rate'),
        sourceStudyRows(['Site','Integration','Grid ID','Inactive families','Count used','Compatible / total','Positive readout','Positive selection'],support),
        node('p','Both lanes retain the full population count. No compatible samples means this integration cannot assess the alternative.','muted'));
    }
    if(strength.reason)section.append(node('p','Rate estimates unavailable. '+sourceStudyText(strength.reason)+'.'));
    else{
      if(strength.rate_choices){
        const region=strength.rate_choices.complete_rates.credible_set;
        masses.push(['Complete rate vectors',region.mass,region.numerical_integration,region.forward_library_error,
          region.independent_integration,x=>x]);
        section.append(sourceStudyRateChoices(strength.rate_choices,saved.inputs.joint_rate_prior.components));
        const active=Object.values(strength.rate_choices).filter(sourceStudyActiveLabel);
        if(active.length){
          const lib=active.some(r=>r.vectors[1].forward_library_error);
          section.append(node('h5','Probability of a positive source rate'),
            sourceStudyRows(['Isotope or family','Prior','Primary','Error','Second','Error',...(lib?['Library error']:[]),'Choice'],
              active.map(r=>{
                const p=r.vectors[1],fmt=sourceStudyNumber;
                return [sourceStudyActiveLabel(r),fmt(p.prior_mass),fmt(p.probability),sourceStudyError(p.numerical_integration),
                  fmt(Math.exp(p.independent_log_probability)),sourceStudyError(p.independent_error),
                  ...(lib?[sourceStudyError(p.forward_library_error)]:[]),
                  r.competing_indices.length?'Unresolved':r.reference_index?'Present':'Absent'];
              })),
            node('p','An isotope is present if any of its parents is active. For repeated isotopes the named family rows refer to one source each. External photons use their own emission rates. Choices use the fixed libraries for the complete observation.','muted'));
        }
        if(strength.share_status==='undefined_share_without_active_parent'){
          section.append(node('p','Isotope shares are undefined for a vector with zero total parent activity.'));
        }
      }
      for(const r of [...strength.sources,...(strength.activity_totals||[]),...(strength.isotope_shares||[])]){
        const share=r.unit==='parent_activity_fraction';
        const unit=share?'%':r.unit==='activity_Bq'?' Bq':' photons/s',energy=r.energy_keV==null?'':' at '+r.energy_keV+' keV';
        const format=x=>share?String(+(100*x).toPrecision(6)):String(x);
        const label=r.aggregate?(r.source_id?sourceLabel(r.source_id)+' combined activity':'Total parent activity')+
          ' ('+r.family_ids.join(', ')+')':share?sourceLabel(r.source_id)+' share of total parent activity':r.source_id+energy;
        const region=r.credible_set;
        if(region?.numerical_integration)masses.push([label,region.mass,region.numerical_integration,region.forward_library_error,
          region.independent_integration,x=>format(x)+unit]);
        section.append(node('p',label+' · Mean '+format(r.mean)+unit+' · Posterior standard deviation '+format(r.sd)+unit+
          (known||r.spatial_covariance?'.':' · Covariance with distance '+format(r.covariance_with_distance_in_rate_unit_mm)+unit+' × mm.')));
        if(!known&&r.spatial_covariance)section.append(sourceStudyRateCovariance(label,r));
        if(r.numerical_integration&&r.distribution.length>1){
          const describe=e=>e.standard_error==null?sourceStudyText(e.reason||e.status):format(e.standard_error)+unit;
          section.append(node('p','Primary standard error '+describe(r.numerical_integration)+
            (r.independent_mean!=null?' · Second mean '+format(r.independent_mean)+unit+' · Second standard error '+describe(r.independent_error):'')+
            (r.forward_library_error?' · Forward library '+describe(r.forward_library_error):'')));
        }
        if(r.credible_set)section.append(node('p','Credible set · '+r.credible_set.values.map(format).join(', ')+unit+
          ' · Probability '+r.credible_set.mass));
        else if(r.distribution?.length===1)section.append(node('p','Fixed by the declared grid.'));
      }
      const joint=strength.joint_parent_activities_Bq;
      if(joint?.spatial_spread)section.append(sourceStudyActivitySpread(joint));
      if(joint?.updates_by_position)section.append(sourceStudyActivityEvidence(joint));
      if(joint?.credible_set){
        const region=joint.credible_set,vector=v=>'('+v.join(', ')+') Bq';
        section.append(node('h5','Joint parent activities · '+joint.family_ids.join(', ')),
          node('p','Credible set · '+region.values.map(vector).join(' · ')));
        masses.push(['Joint parent activities',region.mass,region.numerical_integration,region.forward_library_error,
          region.independent_integration,vector]);
      }
      for(const [name,coordinate] of [['position_set','Position'],['distance_set_mm','Distance (mm)']]){
        const region=joint?.[name];
        if(!region)continue;
        const title=coordinate+' and parent activities';
        section.append(sourceStudyDetails(title+' · '+region.values.length+' combinations in the credible set',box=>{
          const table=node('table'),head=node('thead'),header=node('tr'),body=node('tbody');
          for(const label of [coordinate,...joint.family_ids.map(k=>k+' (Bq)'),'Joint probability']){
            const th=node('th',label);th.scope='col';header.append(th);
          }
          head.append(header);table.append(head,body);
          for(const [i,values] of region.values.entries()){
            const tr=node('tr');
            for(const value of [...values,region.member_probabilities[i]])tr.append(node('td',String(value)));
            body.append(tr);
          }
          box.append(table);
        }));
        const format=([x,...rates])=>x+(name==='position_set'?'':' mm')+' ('+rates.join(', ')+') Bq';
        if(region.choice)section.append(sourceStudyJointChoice(title+' · Joint choice',region.choice,format));
        masses.push([title,region.mass,region.numerical_integration,region.forward_library_error,
          region.independent_integration,format]);
      }
      if(strength.share_status==='fraction_outside_numeric_range')section.append(node('p','The activity shares exceed the available numerical precision.'));
      const pairs=(strength.rate_pairs||[]).filter(p=>p.correlation!=null);
      if(pairs.length)section.append(node('p','Posterior rate correlations · '+
        pairs.map(p=>p.source_ids.join(' and ')+' '+p.correlation.toPrecision(4)).join(' · ')));
    }
    const evidence=sourceStudyDetails('Rate prior, numerical checks and joint probabilities',
      box=>box.append(sourceStudySection('Full grid',{prior:saved.inputs.joint_rate_prior,...strength})));
    section.append(node('p',strength.scope,'muted'),evidence);
  }
  if(masses.length){
    const table=node('table'),head=node('thead'),header=node('tr'),body=node('tbody');
    const library=!!report.forward_library_error;
    for(const name of ['Region','Probability','Integration error',...(library?['Library error']:[]),
      'Second probability','Membership in second integration']){
      const th=node('th',name);th.scope='col';header.append(th);
    }
    head.append(header);table.append(head,body);
    const se=e=>e?.standard_error==null?sourceStudyText(e?.reason||e?.status):
      e.status==='constant_on_declared_support'?'0 (full support)':e.standard_error.toPrecision(4);
    for(const [label,mass,primary,lib,comparison,format] of masses){
      const tr=node('tr'),th=node('th',label);th.scope='row';
      tr.append(th,node('td',String(mass)),node('td',se(primary)));
      if(library)tr.append(node('td',se(lib)));
      const changes=[];
      if(comparison?.added?.length)changes.push('Added '+comparison.added.map(format).join(', '));
      if(comparison?.removed?.length)changes.push('Removed '+comparison.removed.map(format).join(', '));
      tr.append(node('td',sourceStudyText(comparison?.original_region_mass)),
        node('td',comparison?.original_region_mass==null?'Unavailable':changes.join(' · ')||'Unchanged'));
      body.append(tr);
    }
    section.append(node('h5','Probability of each returned region'),table,
      node('p','Both probabilities and the standard errors use the original region. The last column shows changes when the second integration selects its own region on the same observation.','muted'));
  }
  const details=sourceStudyDetails('Numerical agreement and input records',
    box=>box.append(sourceStudySection('Evidence',saved.checks)));
  section.append(details,node('p',saved.scope,'muted'));return section;
}
function sourceStudyIsotopeScores(section,all){
  const axes=[...(all.isotopes||[]),...(all.family_presence||[])];
  if(!axes.length)return;
  const fmt=sourceStudyNumber;
  const decisions=[],scores=[];
  for(const r of axes){
    const label=sourceStudyActiveLabel(r);
    for(const block of r.by_truth){
      const d=block.decisions;
      decisions.push([label,block.present==null?'Unassigned':block.present?'Present':'Absent',block.denominator,d.present||0,d.absent||0,d.undecided||0,d.unavailable||0]);
    }
    scores.push([label,r.scored+' / '+all.denominator,...['brier','second_brier','log_loss','second_log_loss'].map(k=>
      r.mean[k]==null?'Unavailable':fmt(r.mean[k]))]);
  }
  if(scores.length)section.append(node('h5','Positive activity by isotope and source'),
    sourceStudyRows(['Isotope or source','Truth','Originals','Called present','Called absent','Undecided','Unavailable'],decisions),
    sourceStudyRows(['Isotope or source','Scored','Brier','Second Brier','Log loss','Second log loss'],scores),
    node('p','Lower scores indicate more probability on the true state. Both integrations use the same cases. A probability can be scored even when the decision is undecided.','muted'));
}
function sourceStudyFamilyErrors(section,all){
  const fmt=sourceStudyNumber;
  if(all.given_true_activity)section.append(sourceStudyDetails('Location errors given the recorded parent activities',panel=>{
    const scores=all.given_true_activity,rows=[];
    for(const [key,name] of [['primary','Primary'],['matched_primary','Matched primary'],['matched_second','Matched second']]){
      const r=scores[key];
      if(!r.available||(key==='matched_primary'&&r.available===scores.primary.available))continue;
      for(const axis of ['position','distance']){
        const v=r[axis];
        rows.push([sourceStudyText(axis),name,r.available+' / '+scores.denominator,fmt(Math.sqrt(v.marginal_mm2)),
          fmt(Math.sqrt(v.conditional_mm2)),fmt(Math.sqrt(v.conditional_variance_mm2))]);
      }
    }
    panel.append(node('p','After sealing the estimates, compare the marginal location with the centre for the known parent vector on the same originals. Only unique assignments qualify. Conditional scores do not enter location decisions or coverage.','muted'),
      sourceStudyRows(['Quantity','Integration','Cases','Marginal RMSE (mm)','Given activity RMSE (mm)','Given activity RMS spread (mm)'],rows));
  }));
  if(all.activity_totals?.length)section.append(node('h5','Combined parent activities'),
    sourceStudyRows(['Parent group','Families','Scored / original','Ambiguous assignments','Bias (Bq)','RMSE (Bq)',
      'Matched','Change RMS (Bq)','Covered / original'],all.activity_totals.map(r=>[
        r.source_id?sourceLabel(r.source_id):'All parents',r.family_ids.join(', '),r.available+' / '+all.denominator,
        r.ambiguous_family_cases,fmt(r.bias_Bq),fmt(r.rmse_Bq),r.matched,fmt(r.change_rms_Bq),r.coverage.hits+' / '+all.denominator])),
    node('p','Ambiguous assignments count only when the known family configuration fixes the sum despite indistinguishable individual parents. External photons and initial inventories are excluded.','muted'));
  if(all.position_rate_errors?.length)section.append(sourceStudyDetails('Joint position and activity errors',panel=>{
    const rows=[];
    for(const r of all.position_rate_errors){
      const share=r.unit==='parent_activity_fraction';
      const label=share?sourceLabel(r.source_id)+' share':r.aggregate?
        (r.source_id?sourceLabel(r.source_id)+' total':'All parents'):r.source_id;
      for(const [key,name] of [['primary','Primary'],['matched_primary','Matched primary'],['matched_second','Matched second']]){
        if(key==='matched_primary'&&r.matched===r.available)continue;
        for(const [axis,v] of Object.entries(r[key])){
          rows.push([label,sourceStudyText(axis),name,(key==='primary'?r.available:r.matched)+' / '+r.denominator,
            share?'fraction × mm':'Bq × mm',fmt(v.error_product),fmt(v.covariance)]);
        }
      }
    }
    panel.append(node('p','Each row averages the signed coordinate error times the activity or share error and the corresponding posterior covariance on the same original acquisitions. The error product includes bias. Known coordinates and replays are excluded.','muted'),
      sourceStudyRows(['Source','Axis','Integration','Cases','Units','Mean error product','Mean covariance'],rows));
  }));
  if(all.families?.length){
    section.append(node('h5','Activity errors for individual sources'),
      sourceStudyRows(['Family','Isotope','XYZ (mm)','Returned / original','Bias (Bq)','RMSE (Bq)',
        'Matched','Change RMS (Bq)','Covered / original'],all.families.map(f=>[
        f.family_id,sourceLabel(f.source_id),f.source_mm?.join(', ')||'Localized group',f.available+' / '+all.denominator,
        fmt(f.bias_Bq),fmt(f.rmse_Bq),f.matched,fmt(f.change_rms_Bq),f.coverage.hits+' / '+all.denominator])),
      node('p','Bias and root mean square error use returned estimates. The change compares both integrations on matched originals. Only variable rates are scored.','muted'));
  }
}
function sourceStudySourceHoldout(saved){
  const section=node('section'),summary=saved.summary,all=summary.independent;
  if(summary.known_position){
    const site=summary.known_position,cov=all.joint_activity_coverage,fmt=sourceStudyNumber;
    section.append(node('h4','Held-out parent activities · designated site '+site.source_mm.join(', ')+' mm'),
      node('p',all.denominator+' original acquisitions. '+summary.repeated_cases+' replays. '+saved.scope));
    if(summary.forward_overlap_case_ids.length)section.append(node('p','Shared transport seeds. Scores withheld for '+
      summary.forward_overlap_case_ids.join(', ')+'.'));
    if(summary.missing_forward_seed_case_ids.length)section.append(node('p','Unknown forward seeds for '+
      summary.missing_forward_seed_case_ids.join(', ')+'. Descriptive results only.'));
    sourceStudyIsotopeScores(section,all);
    sourceStudyFamilyErrors(section,all);
    section.append(node('h5','Joint parent activity set'),
      node('p','Requested probability '+site.credible_mass+'. Returned and covered '+cov.hits+' / '+cov.denominator+
        '. Missed '+cov.misses+'. Unavailable '+cov.unavailable+'. Bounds including missing outcomes ['+
        cov.completion_bounds.map(fmt).join(', ')+'].'));
    if(cov.simultaneous_returned_and_covered_bounds)section.append(node('p','Sampling bounds at confidence '+
      summary.coverage_confidence+' ['+cov.simultaneous_returned_and_covered_bounds.map(fmt).join(', ')+'].'));
    section.append(sourceStudyDetails('Original cases and replays',box=>box.append(sourceStudySection('Acquisitions',saved.cases))));
    return section;
  }
  const families=[summary.designated_source?.family_id,...(summary.co_located_sources||[]).map(s=>s.family_id)];
  section.append(node('h4',summary.designated_source?'Held-out positions of '+families.join(', '):'Held-out source positions'),
    node('p',all.denominator+' original acquisitions at '+summary.distinct_truth_positions+' distinct known positions. '+
      summary.no_unique_position+' acquisitions have no unique position. '+summary.repeated_cases+' repeats are listed separately.'),
    node('p','Requested probability: '+summary.credible_mass+'. The bounds show the effect of missing outcomes. Errors use available estimates only.','muted'));
  if(summary.forward_overlap_case_ids?.length)section.append(node('p','Forward-library independence is unresolved for '+
    summary.forward_overlap_case_ids.join(', ')+'. These cases remain unavailable and sampling bounds are withheld.'));
  if(summary.missing_forward_seed_case_ids?.length)section.append(node('p','Missing forward-library seeds for '+
    summary.missing_forward_seed_case_ids.join(', ')+'. Only descriptive results are available for this roster.'));
  function byPosition(labels,columns,target=section){
    const rows=[all,...summary.by_truth_position].map(row=>[
      row.source_mm?row.source_mm.join(', '):'All original cases',...columns(row)]);
    target.append(sourceStudyRows(['True position (mm)',...labels],rows));
  }
  const coverage=c=>c?c.hits+' / '+c.denominator+' · bounds ['+c.completion_bounds.join(', ')+']':null;
  byPosition(['Available / original','Wrong / undecided','Position set','Distance set',
    ...(all.distance_interval_coverage?['Distance interval','Mean width (mm)']:[]),'Position error (mm)','Distance bias (mm)'],
    row=>[row.available+' / '+row.denominator,row.choice_counts.wrong+' / '+row.choice_counts.undecided,
      coverage(row.position_coverage),coverage(row.distance_coverage),
      ...(row.distance_interval_coverage?[coverage(row.distance_interval_coverage),row.available_mean_interval_width_mm]:[]),
      row.available_position_rmse_mm,row.available_distance_bias_mm]);
  section.append(node('p','Position error is the root mean square of the three-dimensional displacement. '+saved.scope,'muted'));
  sourceStudyIsotopeScores(section,all);
  sourceStudyFamilyErrors(section,all);
  if(summary.by_other_active_isotopes){
    const named=summary.by_other_active_isotopes.some(r=>Object.keys(r.fixed_family_states||{}).length);
    section.append(node('h5','Localization by background configuration'),
      sourceStudyRows(['Other active isotopes',...(named?['Fixed sources of repeated isotopes']:[]),'Returned / original','Position RMSE (mm)','Distance RMSE (mm)',
        'Position set','Distance set','Distance interval'],summary.by_other_active_isotopes.map(r=>[
        r.other_active_isotopes.map(k=>sourceLabel(k)).join(', ')||'None',
        ...(named?[Object.entries(r.fixed_family_states).map(([k,v])=>k+' '+(v==null?'unassigned':v?'on':'off')).join(', ')]:[]),
        r.available+' / '+r.denominator,
        sourceStudyNumber(r.position_rmse_mm),sourceStudyNumber(r.distance_rmse_mm),
        coverage(r.position_coverage),coverage(r.distance_coverage),coverage(r.distance_interval_coverage)])),
      node('p','All estimates average over the declared background alternatives. Grouping uses configured parent activities after estimation. These descriptive bounds include missing cases.','muted'));
  }
  if(all.matched_means)section.append(sourceStudyDetails('Compare estimates on the same held-out acquisitions',panel=>{
    panel.append(node('p','Both columns use only originals with estimates from both integrations. The change is the root mean square distance between estimates. All errors are in mm.'));
    for(const axis of ['position','distance']){
      panel.append(node('h5',axis==='position'?'Position':'Distance to the crystal centre'));
      byPosition(['Matched / original','Primary error','Second error','Change'],row=>{
        const m=row.matched_means,e=m?.[axis];
        return [(m?.available||0)+' / '+row.denominator,...[e?.primary_rmse_mm,e?.second_rmse_mm,e?.change_rms_mm].map(sourceStudyNumber)];
      },panel);
    }
  }));
  if(saved.cases?.some(r=>r.displacement_errors))section.append(sourceStudyDetails('Uncertainty in the position error of each original acquisition',panel=>{
    panel.append(node('p','The position error is the distance from the estimated mean to the known position. Its uncertainty uses all three coordinate errors and their correlations. When the two positions coincide there is no direction to project onto.'));
    const rows=[];
    for(const r of saved.cases){
      if(r.input.repeat_of!=null)continue;
      if(!r.displacement_errors){
        rows.push([r.input.case_id,'Unavailable',null,null,null]);
        continue;
      }
      for(const [key,title] of [['primary','Primary'],['independent_check','Second'],['forward_library','Library']]){
        const v=r.displacement_errors[key];
        if(v)rows.push([r.input.case_id,title,sourceStudyNumber(v.displacement_mm),
          v.standard_error_mm==null?sourceStudyText(v.status):sourceStudyNumber(v.standard_error_mm),
          sourceStudyNumber(v.correlation_with_distance_error)]);
      }
    }
    panel.append(sourceStudyRows(['Acquisition','Source of error','Position error (mm)','Standard error (mm)','Correlation with signed distance error'],rows));
  }));
  if(all.truth_log_scores){
    section.append(node('h5','Change in log probability at the true source'),
      node('p','Positive values mean the observation raised the probability of the truth. Means use scoreable original cases only. Both integrations use those same cases.','muted'));
    const pick=node('select'),label=node('label','Score '),panel=node('div');
    const scores=[['position','Position'],['distance','Distance'],['within_radius','Position at the true distance']];
    if(all.truth_log_scores.activity_marginal)scores.push(['activity_marginal','Parent activities over all positions']);
    if(all.truth_log_scores.activity_at_position)scores.push(['activity_at_position','Parent activities at the true position']);
    if(all.truth_log_scores.activity_joint_position)scores.push(['activity_joint_position','Position and parent activities together']);
    if(all.truth_log_scores.activity_joint_distance)scores.push(['activity_joint_distance','Distance and parent activities together']);
    for(const [key,title] of scores){
      const option=node('option',title);option.value=key;pick.append(option);
    }
    label.append(pick);section.append(label,panel);
    const show=()=>{
      panel.replaceChildren();
      if(pick.value.startsWith('activity_')){
        const unresolved=all.truth_log_scores[pick.value].numerically_unresolved;
        const reference={activity_at_position:'parent activities at the true position',activity_marginal:'parent activities over all positions',
          activity_joint_position:'the joint position and parent activities',activity_joint_distance:'the joint distance and parent activities'};
        panel.append(node('p','The reference uses '+reference[pick.value]+' after anchor selection. '+
          unresolved+' original cases have unresolved numerical changes and remain in the unavailable count.'));
      }
      byPosition(['Scored / original','Fixed','Unavailable','Mean change (nats)','Second mean (nats)','Both increased','Both decreased'],row=>{
        const s=row.truth_log_scores[pick.value];
        return [s.available+' / '+s.denominator,s.fixed,s.unavailable,s.mean_gain,s.mean_second_gain,s.both_increased,s.both_decreased];
      },panel);
    };
    pick.onchange=show;show();
  }
  if(all.radius_counts){
    section.append(node('h5','Distance choices after combining positions at the same radius'));
    const labels=['correct','wrong','undecided','fixed','unavailable'];
    byPosition(['Correct','Wrong','Undecided','Fixed by design','Unavailable'],
      row=>labels.map(key=>row.radius_counts[key]));
    const methods=all.radius_methods;
    if(methods?.paired_projection)section.append(node('p',methods.paired_projection+
      ' cases use original paired draws to calculate the error after pooling positions at each radius.','muted'));
    if(!methods||methods.legacy_triangle_bound)section.append(node('p',(methods?methods.legacy_triangle_bound+' cases':'Older estimates')+
      ' use the conservative upper bound from the available position contrasts.','muted'));
  }
  if(all.parent_choice_counts){
    section.append(node('h5','Joint parent activity choices'),
      node('p','Each original acquisition counts once. Photon backgrounds are summed before comparing activities. Choices use numerical separation on the same fixed forward libraries.','muted'));
    byPosition(['Correct','Wrong','Undecided','Unavailable'],row=>
      ['correct','wrong','undecided','unavailable'].map(k=>row.parent_choice_counts[k]));
    section.append(sourceStudyDetails('Actual and returned activity vectors',panel=>{
      const order=summary.joint_rate_prior.components[0].source_activities_Bq.map(s=>s.source_id);
      panel.append(node('p','Family order · '+order.join(', '),'muted'));
      const show=v=>v?'('+v.join(', ')+')':null;
      const rows=saved.cases.filter(r=>r.input.repeat_of==null).map(r=>[r.input.case_id,
        show(r.joint_truth_Bq),show(r.chosen_activities_Bq),r.competing_activities_Bq?.map(show).join(' · '),
        sourceStudyText(r.parent_choice_status==='unavailable'&&r.joint_activity_status!=='available'?
          r.joint_activity_status:r.parent_choice_status)]);
      panel.append(sourceStudyRows(['Acquisition','True (Bq)','Returned (Bq)','Competing (Bq)','Outcome'],rows));
    }));
  }
  for(const field of ['activity','share']){
    if(!all[field])continue;
    const share=field==='share',unit=share?'percentage points':'Bq',suffix=share?'':'_Bq';
    const scale=x=>x==null?null:share?100*x:x;
    section.append(node('h5',share?'Share of total parent activity · '+sourceLabel(summary.designated_source.source_id):
      'Parent activity · '+summary.designated_source.family_id));
    byPosition(['Available / original','Bias ('+unit+')','Root mean square error ('+unit+')','Set coverage'],row=>{
      const s=row[field];
      return [s.available+' / '+s.denominator,scale(s['bias'+suffix]),scale(s['rmse'+suffix]),coverage(s.coverage)];
    });
    if(all[field].matched_means)byPosition(['Matched / original','Primary RMSE ('+unit+')','Second RMSE ('+unit+')','RMS change ('+unit+')'],row=>{
      const m=row[field].matched_means;
      return [(m?.available||0)+' / '+row.denominator,...[m?.primary_rmse,m?.second_rmse,m?.change_rms].map(scale)];
    });
  }
  const details=sourceStudyDetails('Bias, root mean square errors and all case records',
    box=>box.append(sourceStudySection('Acquisitions, repeats and unavailable outcomes',saved)));
  const joint=[['Joint parent activity set','joint_activity_coverage'],['Position and activities','position_activity_coverage'],
    ['Distance and activities','distance_activity_coverage']].filter(([,key])=>all[key]);
  if(joint.length){
    section.append(node('h5','Joint coverage by true position'));
    byPosition(joint.map(([title])=>title),row=>joint.map(([,key])=>coverage(row[key])));
    for(const [label,key] of [['Position','position_activity_choices'],['Distance','distance_activity_choices']]){
      if(!all[key])continue;
      section.append(node('h5',label+' and parent activities selected together'));
      byPosition(['Both correct',label+' wrong','Activities wrong','Both wrong','Undecided','Unavailable'],row=>
        ['correct','wrong_coordinate','wrong_activities','both_wrong','undecided','unavailable'].map(k=>row[key][k]||0));
    }
  }
  if(all.distance_interval_coverage){
    const regions=[['Position set',all.position_coverage],['Distance set',all.distance_coverage],['Central distance interval',all.distance_interval_coverage]];
    if(all.activity?.coverage)regions.push(['Parent activity set',all.activity.coverage]);
    if(all.share?.coverage)regions.push(['Isotope share set',all.share.coverage]);
    for(const [title,key] of joint)regions.push([title,all[key]]);
    section.append(node('h5','Containment and returned probability'));
    for(const [title,c] of regions){
      const band=c.simultaneous_returned_and_covered_bounds,paired=c.integration_comparison;
      section.append(node('p',title+' · '+(c.conditional_on_available==null?'No scoreable result.':
        'Containment among scoreable cases '+c.conditional_on_available+'. Mean probability in the returned region '+c.mean_mass_on_available+'.')+
        ' Fraction returned and covering the truth among all originals '+c.returned_and_covered_fraction+'.'+
        (band?' Simultaneous bounds ['+band.join(', ')+'].':'')+
        (paired?.paired?' Of '+paired.paired+' cases with both integrations, '+paired.only_primary+
          ' covered truth only in the first and '+paired.only_second+' only in the second.':'')));
    }
    if(summary.sampling_bounds)section.append(node('p','Simultaneous confidence level '+summary.coverage_confidence+
      ' over '+summary.sampling_bounds.comparison_count+' comparisons. '+summary.sampling_bounds.scope,'muted'));
  }
  if(all.reported_spread)section.append(sourceStudyDetails('Reported spread and actual errors',panel=>{
    const fmt=sourceStudyNumber,rows=[];
    for(const group of [all,...summary.by_truth_position]){
      const place=group.source_mm?.join(', ')||'All original cases',r=group.reported_spread;
      const lanes=[['Primary',r.primary]];
      if(r.matched_primary.available&&r.matched_primary.available!==r.primary.available)lanes.push(['Matched primary',r.matched_primary]);
      if(r.matched_second.available)lanes.push(['Matched second',r.matched_second]);
      for(const [name,lane] of lanes){
        rows.push([place,name,lane.available+' / '+r.denominator,...['position','distance'].flatMap(axis=>{
          const v=lane[axis];
          return [fmt(v?.spread_rms_mm),fmt(v?.error_rms_mm),fmt(v?.excess_mm2)];
        })]);
      }
    }
    panel.append(node('p','For each row, spread is the square root of the mean posterior variance. Error is the root mean square displacement from the configured source. Excess is mean squared error minus mean variance on those same cases. A positive value means the observed errors were larger. The mix of held-out positions affects this comparison.','muted'),
      sourceStudyRows(['True XYZ (mm)','Integration','Scored / original','Position spread (mm)','Error (mm)','Excess (mm²)','Distance spread (mm)','Error (mm)','Excess (mm²)'],rows));
  }));
  if(all.distance_intervals)section.append(sourceStudyDetails('Distance interval misses and accuracy',panel=>{
    const prior=summary.distance_interval_prior,fmt=sourceStudyNumber;
    panel.append(node('p','A nearer source falls below the lower endpoint. A farther source lies beyond the upper endpoint. Mean gaps use misses on that side only. Tail masses use every returned interval.','muted'));
    byPosition(['Returned / original','Nearer','Mean gap (mm)','Near tail mass','Farther','Mean gap (mm)','Far tail mass'],row=>{
      const m=row.distance_intervals;
      return [m.returned+' / '+m.denominator,...[m.nearer,m.farther].flatMap(t=>[t.count,fmt(t.mean_miss_mm),fmt(t.mean_tail_mass)])];
    },panel);
    panel.append(node('p','Endpoint changes are mean absolute differences in mm between the two integrations on matched originals.','muted'));
    byPosition(['Matched / original','Lower change','Upper change','Nearer in second','Farther in second'],row=>{
      const m=row.distance_intervals;
      return [m.matched+' / '+m.denominator,fmt(m.mean_absolute_change_lower_mm),fmt(m.mean_absolute_change_upper_mm),
        m.nearer.second_count,m.farther.second_count];
    },panel);
    if(prior.credible_mass===1||prior.distinct_radii===1){
      panel.append(node('p',prior.distinct_radii===1?'Distance is fixed on this support.':'The full probability range has no finite interval penalty.'));
      return;
    }
    panel.append(node('p','The prior interval runs from '+fmt(prior.lower_mm)+' to '+fmt(prior.upper_mm)+
      ' mm. The interval score adds width to twice the miss distance divided by one minus the requested probability. Lower scores are better. Positive improvement means a lower score than the prior. All scores are in mm.','muted'));
    byPosition(['Scored / original','Prior','Primary','Improvement','Matched','Matched primary','Matched second'],row=>{
      const s=row.distance_intervals.scores;
      return [s.available+' / '+row.denominator,fmt(s.prior_mm),fmt(s.primary_mm),fmt(s.improvement_mm),s.matched,
        fmt(s.matched_primary_mm),fmt(s.matched_second_mm)];
    },panel);
  }));
  if(summary.by_truth_distance) section.append(sourceStudyDetails('Distance choices and coverage at each radius',panel=>{
    const grid=summary.by_truth_distance,fmt=sourceStudyNumber;
    const joint=!!grid[0]?.distance_activity_coverage;
    const count=c=>c.denominator?c.hits+' / '+c.denominator+' · '+c.unavailable+' missing':'No cases';
    panel.append(node('p','These decisions pool the probabilities of all positions at a common distance before choosing a radius. Each original acquisition appears once. '+summary.source_confusion.unassigned_truth_case_ids.length+
      ' cases lack a unique position on the declared grid and stay in the overall denominator. All distances and errors are in mm.','muted'),
      sourceStudyRows(['True distance','Position IDs','Returned / original','Bias','RMSE','Distance set','Central interval',...(joint?['Distance and activities']:[])],
        grid.map(r=>[r.truth_mm,r.source_ids.join(', '),r.available+' / '+r.denominator,fmt(r.bias_mm),fmt(r.rmse_mm),
          count(r.distance_coverage),count(r.distance_interval_coverage),...(joint?[count(r.distance_activity_coverage)]:[])])));
    if(grid.length===1)panel.append(node('p','The declared positions share one fixed radius. There is no distance choice to score.'));
    else panel.append(sourceStudyRows(['True distance',...grid.map(r=>'Chose '+r.truth_mm),'Undecided','Unavailable','Originals'],
      grid.map(r=>[r.truth_mm,...r.choices.map(c=>c.count),r.undecided,r.unavailable,r.denominator])));
    if(summary.sampling_bounds){
      const bounds=c=>c.simultaneous_returned_and_covered_bounds?.map(fmt).join(' to ')||'No cases';
      panel.append(node('p','The sampling bounds for returning a region that covers truth combine the simultaneous position bounds by original case count. Their confidence level remains '+summary.coverage_confidence+'.','muted'),
        sourceStudyRows(['True distance','Distance set bounds','Central interval bounds',...(joint?['Distance and activities']:[])],
          grid.map(r=>[r.truth_mm,bounds(r.distance_coverage),bounds(r.distance_interval_coverage),
            ...(joint?[bounds(r.distance_activity_coverage)]:[])])));
    }
  }));
  const matrix=summary.source_confusion,choices=node('table'),axes=node('tr'),columns=node('thead'),counts=node('tbody');
  for(const title of ['True source',...matrix.candidate_ids.map(id=>'Chose '+id),'Undecided','Unavailable','Original cases']){
    const th=node('th',title);th.scope='col';axes.append(th);
  }
  columns.append(axes);choices.append(columns,counts);
  for(const row of matrix.rows){
    const tr=node('tr'),th=node('th',row.truth_id+' ('+row.truth_position_mm.join(', ')+') mm');
    th.scope='row';tr.append(th);
    for(const count of [...row.choices.map(c=>c.count),row.undecided,row.unavailable,row.denominator])tr.append(node('td',String(count)));
    counts.append(tr);
  }
  section.append(node('h5','Source choices by true position'),choices,
    node('p',matrix.unassigned_truth_case_ids.length+' original cases lack a unique true position on this grid. '+
      matrix.rows.reduce((sum,row)=>sum+row.wrong_at_same_radius,0)+' wrong choices had the correct distance.','muted'),details);
  return section;
}
function sourceStudyIncidentSource(saved){
  const section=node('section'),n=saved.inputs.original_draws_per_event;
  section.append(node('h4','Common source across the original triggers'),
    node('p','Source position, distance and statistical uncertainty remain unresolved. Each coordinate below is a tested hypothesis. Distances are measured from the crystal centre.'),
    node('p',n===1?'One outer draw per trigger cannot estimate sampling error. The period sum reuses those draws.':
      'Each trigger has '+n+' outer draws. The period sum reuses them. Monte Carlo standard error describes numerical integration only.','muted'));
  const factor=r=>Number.isFinite(r.log_ratio)?String(r.log_ratio):sourceStudyText(r.status);
  const precision=r=>{
    if(Number.isFinite(r.first_order_log_ratio_mcse))return String(r.first_order_log_ratio_mcse);
    if(r.linear_mcse_underflow&&r.status==='available_first_order_empirical_log_moment')
      return 'Below numeric range (natural log '+r.ln_empirical_first_order_log_ratio_mcse+')';
    return 'Unavailable';
  };
  for(const h of saved.hypotheses){
    section.append(node('h5',h.source.id+' · ('+h.source.source_mm.join(', ')+') mm · '+h.distance_from_crystal_center_mm+' mm from centre'));
    const table=node('table'),head=node('thead'),labels=node('tr'),body=node('tbody');
    for(const title of ['Original trigger','Original log factor','Period-summed log factor','Period-summed Monte Carlo standard error']){
      const th=node('th',title);th.scope='col';labels.append(th);
    }
    head.append(labels);table.append(head,body);
    const append=(label,a,b,c)=>{
      const row=node('tr'),th=node('th',String(label));th.scope='row';
      row.append(th,node('td',a),node('td',b),node('td',c));body.append(row);
    };
    h.original.events.forEach((event,i)=>append(event.original_trigger_id,factor(event),
      factor(h.period_sum.events[i]),precision(h.period_sum.paired_errors[i])));
    const joint=h.period_sum.joint_error;
    append('Joint model',factor(h.original.joint),factor(h.period_sum.joint),
      Number.isFinite(joint.log_ratio_mcse)?String(joint.log_ratio_mcse):
      Number.isFinite(joint.ln_log_ratio_mcse)?'Below numeric range (natural log '+joint.ln_log_ratio_mcse+')':'Unavailable');
    const details=sourceStudyDetails('Event conditions, missing terms and numerical errors',
      box=>box.append(sourceStudySection('Original draws',h.original),sourceStudySection('Period sum',h.period_sum)));
    section.append(table,details);
  }
  if(saved.paired_source_contrasts.length){
    section.append(sourceStudyDetails('Paired numerical uncertainty between tested positions',box=>{
      box.append(node('p','Each pair shares spatial draws. Its uncertainty uses the difference for each draw before combining triggers. A missing error leaves the log difference unavailable.','muted'));
      for(const pair of saved.paired_source_contrasts){
        box.append(sourceStudySection(pair.source_ids.join(' minus '),{original:pair.original,period_sum:pair.period_sum}));
      }
    }));
  }
  section.append(node('p',saved.scope,'muted'));
  return section;
}
function sourceStudyEmptyPositions(report){
  const panel=node('section'),fmt=sourceStudyNumber;
  const weighted=report.alternatives.every(a=>a.support[report.moving_family].census);
  const rows=report.alternatives.map(a=>{
    const s=a.summary,g=a.support[report.moving_family];
    return [a.source.id,a.source.source_mm.join(', '),fmt(Math.hypot(...a.source.source_mm)),
      g.groups,s.in_window_parents,fmt(s.numerator_ess),fmt(s.selection_ess),
      s.zero_empirical_signal?'No signal in this library and time window':sourceStudyText(s.status)];
  });
  panel.append(node('h4','Paired source positions with fixed background'),
    node('p',(weighted?'Each position uses a weighted whole-decay library with the original parent clocks. ':'The same parent ordinals and absolute times select different physical histories at each position. ')+'The final ADC sample is at '+fmt(report.last_sample_ns/1e6)+' ms.'),
    sourceStudyRows(['Case','Input xyz (mm)','Distance (mm)','Source pulse groups','Parent onsets through last sample','Readout ESS','Selection ESS','Status'],rows),
    node('p','ESS is effective sample size across the original populations. An all-zero finite library cannot exclude a physical position. No position or uncertainty has been inferred.','muted'));
  if(weighted){
    panel.append(node('h4','Ge energy deposits per emitted parent'),
      sourceStudyRows(['Case','Raw nonzero / total','Weighted probability','Sampling error','Deposit ESS','Unknown response IDs','Unknown probability mass'],
        report.alternatives.map(a=>{
          const g=a.support[report.moving_family],c=g.census;
          return [a.source.id,c.nonzero_parents+' / '+c.initial_parents,fmt(c.hit_probability_estimate),
            fmt(c.hit_standard_error),fmt(c.hit_weight_ess),g.unknown_parent_ids.join(', ')||'None',fmt(g.unknown_parent_mass)];
        })),
      node('p','Angular sampling changes raw counts. The weighted probabilities describe energy deposition before triggering. The two cases share emissions. Unknown waveforms retain their probability mass.','muted'));
  }
  if(report.alternatives.every(a=>a.summary.guided_nonzero_by_id)){
    panel.append(node('h4','Conditional emission sampling at the original arrival times'),
      sourceStudyRows(['Case','Original trigger','Available nonzero parents'],report.alternatives.flatMap(a=>
        a.summary.guided_nonzero_by_id.map(e=>[a.source.id,e.original_trigger_id,e.parents]))),
      node('p','These counts describe simulated marks in each time interval. They do not identify a measured parent. All clocks, zero deposits and unknown waveforms remain in the model.','muted'));
  }
  if(report.alternatives.every(a=>a.summary.reused_noise_residuals!=null)){
    panel.append(node('h4','Selection on the current waveforms'),
      sourceStudyRows(['Case','Reused noise vectors','All anchors retained','Unknown decisions','New anchor evaluations'],
        report.alternatives.map(a=>{
          const s=a.summary;
          return [a.source.id,s.reused_noise_residuals,s.selected,s.unknown_selection,s.new_selector_evaluations];
        })),
      node('p','The two positions share the original Gaussian residuals. Selection frequencies under the proposal are not physical detection probabilities.','muted'));
  }
  return panel;
}
function sourceStudyEmptyStart(result){
  const panel=node('section'),fmt=sourceStudyNumber,s=result.summary;
  panel.append(node('h4','Mixed-source readout from an empty initial inventory'),
    node('p','The input locations and activities are fixed. New decays include their delayed products. All triggers share one ADC history.'),
    sourceStudyRows(['Source family','Input xyz (mm)','Input activity (Bq)'],
      result.inputs.map(f=>[f.family_id,f.coordinates_mm.join(', '),fmt(f.activity_Bq)])),
    sourceStudyRows(['Population','Parents','Zero deposit','Initial daughters removed','Log numerator','Log selection'],
      result.populations.map(p=>[p.id,p.counts.drawn_initial_parents,p.counts.zero_deposit_parents,
        p.initial_deaths_marginalized,fmt(p.log_numerator),fmt(p.log_selection)])),
    node('p','Effective sample size of '+fmt(s.numerator_ess)+' for readout and '+fmt(s.selection_ess)+
      ' for selection, from '+s.population_count+' original populations. '+s.reused_cell_draws+
      ' reused noise draws. Location and uncertainty remain unresolved.','muted'));
  return panel;
}
function sourceStudyEnergyIntegral(paths){
  const panel=node('section'),fmt=sourceStudyNumber,s=paths.summary,c=s.counts;
  const rows=paths.sources.flatMap(p=>p.events.map(e=>[p.source.id,fmt(Math.hypot(...p.source.source_mm)),e.original_trigger_id,
    fmt(e.log_numerator_bounds[0]),fmt(e.log_selection_bounds[0]),fmt(e.log_ratio),sourceStudyText(e.status)]));
  panel.append(node('h4','Joint energy and trigger calculation'),
    node('p',c.direct_reused+' direct contributions and '+s.energy_pairs+' upstream energy pairs. Each pair shares the analog response across source positions.'),
    sourceStudyRows(['Hypothesis','Input distance (mm)','Trigger','Log numerator · lower','Log selection · lower','Log ratio','Status'],rows),
    node('p',s.original_draws_per_event+' spatial draw(s) per trigger. Fixed energy and angle rules. The original trigger windows, noise and arrival phases are shared. Position and uncertainty remain unresolved.','muted'));
  const ref=paths.configuration_reference;
  if(ref)panel.append(node('h4','Original acquisition settings'),
    node('p','Reference only. These settings were read after the calculation. Individual triggers have no assigned parent here.','muted'),
    sourceStudyRows(['Configured source','Activity (Bq)','World xyz (mm)','Radius (mm)','Position tested','Radius tested'],
      ref.sources.map(s=>[s.source_id,fmt(s.activity_Bq),s.coordinates_mm.join(', '),fmt(s.distance_mm),
        s.position_tested?'Yes':'No',s.radius_tested?'Yes':'No'])));
  return panel;
}
function sourceStudyEnergyProfile(report){
  const panel=node('section'),fmt=sourceStudyNumber,data=report.summary,rows=[];
  for(const e of data.events){
    const id=e.original_trigger_id;
    if(e.status!=='conditional_kinematics'){
      rows.push([id,sourceStudyText(e.status),fmt(e.measured_free_rms),'Unavailable','Unavailable']);
      continue;
    }
    const row=(name,r)=>[id,name,fmt(e.measured_free_rms),fmt(r.absorption),fmt(r.escape)];
    for(const p of e.direct)rows.push(row(p.source_id+' · direct',p));
    rows.push(row('Any direct direction',e.any_direct_direction),row('One upstream scatter · free angles',e.one_upstream_scatter));
  }
  panel.append(node('h4','Photon energy constraints at the measured sites'),
    node('p','Residual RMS in nominal noise units. The free energy reference uses the saved fit order. Each constrained column takes the lowest residual across both declared lines and all six orders at the same first arrival.','muted'),
    sourceStudyRows(['Trigger','Incidence','Free reference','Absorption','Escape'],rows));
  for(const e of data.events)if(e.center_only_slots.length)panel.append(node('p',
    'Trigger '+e.original_trigger_id+' uses a hypothetical centre for slot '+e.center_only_slots.join(', ')+'.'));
  if(data.common_direct.length)panel.append(sourceStudyRows(['Common direct source','Input distance (mm)','Pooled residual RMS'],
    data.common_direct.map(p=>[p.source_id,fmt(p.distance_mm),fmt(p.rms)])));
  panel.append(node('p','Free angles omit material placement. Pooled residuals compare disjoint windows and do not supply source probabilities or distance estimates.','muted'));
  if(report.vertices){
    const paths=report.vertices.summary.flatMap(p=>p.events.map(e=>[p.source_id,e.original_trigger_id,
      e.witnessed+' / '+e.profiles,e.G4_Al?fmt(e.G4_Al.rms):'—',e.G4_AIR?fmt(e.G4_AIR.rms):'—']));
    panel.append(node('h4','Single upstream scatter at the energy minima'),
      sourceStudyRows(['Source','Trigger','Physical paths','Best RMS in Al','Best RMS in air'],paths),
      node('p','Counts cover line, order and terminal combinations with an explicit vertex. A missing vertex at the minimum leaves other energies open.','muted'));
  }
  if(report.transfer){
    const t=report.transfer,ids=t.source_points.map(s=>s.id);
    const pairs=t.summary.flatMap(e=>e.paired.map(row=>[e.original_trigger_id,row.order.join(' → '),
      fmt(row.incident_keV),row.terminal,...ids.map(id=>Number(row.densities[id]).toExponential(4))]));
    panel.append(node('h4','Upstream scatter and first Ge interaction'),
      node('p','Paired conditional density ('+t.density_units+') at fixed energies and measured coordinates. '
        +t.points_per_material+' angular nodes per available material. Later interactions, energy integration and trigger selection are omitted.','muted'),
      sourceStudyRows(['Trigger','Slot order','Line (keV)','Terminal',...ids],pairs));
    for(const e of t.summary){
      const count=Object.entries(e.statuses).filter(([key])=>key.startsWith('unknown')).reduce((n,[,v])=>n+v,0);
      if(count)panel.append(node('p','Trigger '+e.original_trigger_id+' has '+count+' unresolved transfer terms.'));
    }
  }
  return panel;
}
function sourceStudyClusterCones(report,noise,response,readout){
  const panel=node('section'),fmt=sourceStudyNumber,g=report.geometry;
  const points=[...report.points].sort((a,b)=>a.distance_mm-b.distance_mm);
  panel.append(node('h4','Common source geometry across measured cells'),
    node('p','Slots with the same strip pair share one energy centroid. '+report.nominal_triples+
      ' line and order combinations give '+points.length+' nominal external intersections. '+
      report.unresolved_triples+' combinations are numerically unresolved.'),
    sourceStudyRows(['Trigger','Strip pair','Slots','Energy (keV)','Centroid XYZ (mm)'],report.events.flatMap(e=>
      e.clusters.map(c=>[e.original_trigger_id,c.cell.join(', '),c.slots.join(', '),fmt(c.energy_keV),c.position_mm?.map(fmt).join(', ')]))),
    node('p','At '+fmt(report.model.tolerance_deg)+'° angular tolerance the far field is '+
      sourceStudyText(g.far_field?.status??'unknown')+'. These bands show geometric compatibility only.'),
    sourceStudyRows(['From centre (mm)','To (mm)','Status'],g.radial_summary.map(b=>
      [fmt(b.radial_mm[0]),fmt(b.radial_mm[1]),sourceStudyText(b.status)])));
  if(!points.length)return panel;
  const label=node('label','Inspect an intersection by distance '),pick=node('select'),detail=node('div');
  points.forEach((p,i)=>pick.append(new Option((i+1)+' · '+fmt(p.distance_mm)+' mm',String(i))));
  label.append(pick);
  const show=()=>{
    const p=points[Number(pick.value)],rows=report.events.map((event,i)=>{
      const b=event.branches[p.branch_indices[i]];
      return [event.original_trigger_id,fmt(b.incident_keV),b.order.map(k=>event.clusters[k].cell.join(',')).join(' → '),
        fmt(b.cone.half_angle_deg),fmt(p.radial_derivative_mm_per_degree?.[i])];
    });
    detail.replaceChildren(node('p','Detector-centred XYZ (mm)  '+p.real_mm.map(fmt).join(', ')),
      sourceStudyRows(['Trigger','Line (keV)','Strip-pair order','Cone angle (°)','Local radial change (mm/°)'],rows));
    const index=report.points.indexOf(p),local=noise?.points[index];
    if(local?.status==='local_noise_only'){
      const parts=local.radial_variance_by_trigger_mm2.map((v,i)=>
        report.events[i].original_trigger_id+' · '+fmt(Math.sqrt(v))+' mm');
      detail.append(node('p','Local radial noise scale '+fmt(local.radial_noise_scale_mm)+
        ' mm. Individual trigger contributions in quadrature  '+parts.join(', ')));
    }else if(local)detail.append(node('p','Noise sensitivity unavailable ('+sourceStudyText(local.status)+').'));
    if(response){
      const factors=response.points[index].factors.map(f=>{
        const event=report.events.find(e=>e.original_trigger_id===f.original_trigger_id);
        const branch=event.branches[f.branch_index];
        const order=branch.order.map(k=>event.clusters[k].cell.join(',')).join(' → ');
        return [f.original_trigger_id,fmt(branch.incident_keV),order,sourceStudyText(f.status),
          fmt(f.incoming_optical_depth),fmt(f.cosine_residual),fmt(f.log_cosine_delta_coefficient),fmt(f.log_local_guide)];
      });
      detail.append(node('h4','Two-scatter escape at this position'),
        sourceStudyRows(['Trigger','Line (keV)','Strip-pair order','Status','Optical depth','Cosine residual',
          'ln coefficient','ln noise guide'],factors),
        node('p','The coefficient multiplies the exact cone constraint in cosine (mm⁻⁶ keV⁻² per emitted photon). The local guide spreads that constraint using nominal electronic noise. Neither column includes trigger selection or source probabilities.','muted'));
    }
    if(readout){
      const rows=readout.events.flatMap((e,j)=>e.orders.flatMap(o=>{
        const order=o.order.map(k=>report.events[j].clusters[k].cell.join(',')).join(' → ');
        const prefix=[e.original_trigger_id,order,fmt(e.first_positive_ns),fmt(o.unrestricted_rms)];
        if(o.status!=='available')return [[...prefix,'—','—','—',sourceStudyText(o.status)]];
        return o.curves.filter(c=>c.point_index===index).map(c=>[
          ...prefix,fmt(c.incident_keV),fmt(c.limiting_second_deposit_keV),fmt(c.minimum_rms),
          sourceStudyText(c.minimum_location??c.status)]);
      }));
      detail.append(node('h4','Full waveform at fixed cell positions and onset'),
        sourceStudyRows(['Trigger','Strip-pair order','Onset (ns)','Free RMS','Line (keV)','Second recoil (keV)','Escape RMS','Minimum'],rows),
        node('p','Root mean square (RMS) residuals use nominal noise units. Free RMS allows both energies to vary. Escape RMS fixes the first recoil from the source direction and restricts the second to the Compton range. A boundary limit may be unattainable.','muted'));
    }
  };
  pick.onchange=show;show();
  panel.append(label,detail,node('p','The list is ordered by distance. Each derivative varies one cone opening angle while holding the others fixed. No probability or calibrated interval is assigned.','muted'));
  if(noise)panel.append(node('p','Noise scales hold the cell grouping and branch fixed at the saved fits. They exclude model error, source ambiguity and selection effects.','muted'));
  return panel;
}
function sourceStudyRecoil(report){
  const panel=node('section'),s=report.summary;
  panel.append(node('h4','Sensitivity to bound-electron motion'),
    node('p','Each column counts directions where the highest first-recoil energy density favors a finite location or the far field. The second energy is unrestricted.'),
    sourceStudyRows(['Trigger','Stationary electron · finite / far','Bound electron · finite / far'],
      report.records.filter(r=>r.terms).map(r=>[r.original_trigger_id,r.stationary.join(' / '),r.empirical.join(' / ')])),
    node('p',s.known+' of '+s.terms+' energy responses available. The count compares models on the same rays. It does not measure source probability.','muted'));
  return panel;
}
function sourceStudyQuietClock(clock,trigger){
  const panel=node('section'),pct=x=>(100*x).toFixed(3)+'%',lower=x=>pct(Math.floor(x*1e5)/1e5);
  panel.append(node('h4','Background current across all original windows'),
    node('p','Each parent is counted once across the shared clock. Earlier pulses can still contribute voltage when no current enters a window.'),
    sourceStudyRows(['Background','No additional current','Unresolved mass','No earlier signal guaranteed'],
      clock.positions.map(p=>[p.source.id,lower(p.summary.quiet_probability_bounds[0])+' – '+pct(Math.ceil(p.summary.quiet_probability_bounds[1]*1e5)/1e5),
        pct(p.summary.unresolved_probability),pct(p.summary.no_possible_start_probability)])));
  if(trigger)panel.append(node('h4','Retention of the fixed pulse additions'),
    sourceStudyRows(['Pattern','Background','All anchors retained, at least','Maximum −log retention'],
      trigger.groups.flatMap((g,i)=>g.alternatives.map(a=>[i+1,a.source.id,lower(a.joint_retention_bounds[0]),
        sourceStudyNumber(a.max_log_selection_adjustment)]))),
    node('p','The lower bounds include tail voltages, noise, digitization and multistrip selection. Other histories may also pass. The conditions apply only to the injected patterns.','muted'));
  return panel;
}
function sourceStudyTwoCellUnion(report,adc,transfer,predictions,terminal){
  const panel=node('section'),fmt=sourceStudyNumber,events=report.events,s=report.summary;
  const unknown=s.unresolved_original_trigger_ids;
  panel.append(node('h4','Original two-site positions on the full readout clock'),
    node('p',s.nominal_points+' nominal intersections from '+s.triples+' line and order combinations. '+
      (unknown.length?'The original reconstruction remains unresolved for '+unknown.join(', ')+'. ':'')+
      'These intersections are conditional guides. They do not establish source positions or a distance interval.'),
    sourceStudyRows(['Trigger','Original fit','First onset (ns)','Strip-pair order','Deposits (keV)','Free RMS'],
      events.flatMap(e=>e.orders.map(o=>[e.original_trigger_id,sourceStudyText(e.fit_status),fmt(e.first_active_ns),
        o.order.map(i=>e.cells[i].join(',')).join(' → '),o.deposits_keV?.map(fmt).join(', '),fmt(o.unrestricted_rms)]))));
  if(adc){
    const groups=adc.groups;
    panel.append(node('p','At the fixed energy peaks, the '+adc.summary.points+' intersections give '+
      groups.length+' distinct pulse patterns. Locations within one pattern share the same electronic response.'),
      sourceStudyRows(['Pattern','Locations','Background','Selected / used','Unknown decisions','Effective samples (signal / selection)'],
        groups.flatMap((g,i)=>g.alternatives.map(a=>{
          const v=a.summary;
          return [i+1,g.point_indices.length,a.background_source_id,v.selected+' / '+v.reused_residuals,
            v.unknown,fmt(v.numerator_ess)+' / '+fmt(v.selection_ess)];
        }))),
      node('p','Each pattern is added to the complete saved background before digitization. Counts use shared noise samples. Missing native responses and concentrated weights prevent a source ranking.','muted'));
  }
  if(report.points.length){
    const label=node('label','Inspect a conditional location '),pick=node('select'),detail=node('div');
    const entries=report.points.map((p,i)=>({p,i})).sort((a,b)=>a.p.distance_mm-b.p.distance_mm);
    for(const {p,i} of entries){
      const group=adc?.groups.findIndex(g=>g.point_indices.includes(i));
      pick.append(new Option((group>=0?'Pattern '+(group+1)+' · ':'')+fmt(p.distance_mm)+' mm',String(i)));
    }
    const show=()=>{
      const p=report.points[Number(pick.value)];
      detail.replaceChildren(node('p','XYZ (mm)  '+p.position_mm.map(fmt).join(', ')+
        '. Radial noise scale with positions and clocks held fixed  '+fmt(p.fixed_position_radial_noise_mm)+' mm.'),
        sourceStudyRows(['Trigger','Line (keV)','First strip pair','Second strip pair','Escape (keV)'],
          events.map((e,i)=>{
            const b=e.branches[p.branch_indices[i]];
            return [e.original_trigger_id,fmt(b.incident_keV),...b.order.map(k=>e.cells[k].join(',')),fmt(b.escape_keV)];
          })));
      const entry=transfer?.points[Number(pick.value)];
      if(entry)detail.append(sourceStudyRows(['Trigger','Optical depth','Transmission','ln coefficient'],
        entry.factors.map((f,i)=>[events[i].original_trigger_id,fmt(f.incoming_optical_depth),
          fmt(f.incoming_optical_depth==null?null:Math.exp(-f.incoming_optical_depth)),fmt(f.log_cosine_delta_coefficient)])),
        node('p','Log of local source volume per three first-recoil energies (mm³/keV³)  '+fmt(entry.log_volume)+
          '. The per-photon coefficients multiply cone constraints. Neither quantity gives a source probability.','muted'));
      if(terminal){
        detail.append(node('h4','Two-energy response including escape from Ge'),
          node('p','For each trigger, the strongest available continuation at fixed sites uses the measured energy covariance. Columns show natural logs of relative waveform factors per mm³ and the escape to absorption ratio at the finite point.'),
          sourceStudyRows(['Trigger','Finite log factor','Far-field log factor','Log escape / absorption'],
            terminal.records.map(r=>{
              const q=r.points[Number(pick.value)],v=q?.finite;
              const ratio=v?.escape_known_log_per_mm3_keV2!=null&&v?.absorption_known_log_per_mm3_keV2!=null
                ?v.escape_known_log_per_mm3_keV2-v.absorption_known_log_per_mm3_keV2:null;
              return [r.original_trigger_id,fmt(v?.combined_voltage_log_per_mm3??null),
                fmt(q?.parallel?.combined_voltage_log_per_mm3??null),fmt(ratio)];
            })),
          node('p','The incident flux and first angular density are separate. These factors alone do not rank source positions.','muted'));
      }
      if(predictions){
        const summary=predictions.summary;
        detail.append(node('h4','Other triggers along this direction'),
          node('p',summary.available+' of '+summary.prediction_ids+' other windows have two-site responses. '+
            summary.fitted+' have a resolved original fit. Compare the selected location with a parallel beam along the same ray.'),
          sourceStudyRows(['Trigger','Original status','Compatible / saved modes','Finite RMS','Far-field RMS'],
            predictions.records.map(r=>{
              const pair=r.rms[Number(pick.value)];
              return [r.original_trigger_id,sourceStudyText(r.fit_status),r.compatible_modes+' / '+r.modes,
                fmt(pair?.[0]??null),fmt(pair?.[1]??null)];
            })),
          node('p','Each entry is the smallest projected waveform residual in nominal noise units across available orders, lines, modes and terminal outcomes. Sites and onsets are held fixed. These same-acquisition comparisons cannot establish common membership or calibrated distance.','muted'));
      }
    };
    label.append(pick);pick.onchange=show;show();panel.append(label,detail);
  }
  return panel;
}
function sourceStudyClusterHistory(report,linear){
  const panel=node('section'),fmt=sourceStudyNumber,s=report.summary,bounds=report.conditional_bounds;
  const range=(key,index)=>{
    const values=bounds[key].map(r=>r.unrestricted_rms[index]);
    return fmt(Math.min(...values))+' – '+fmt(Math.max(...values));
  };
  panel.append(node('h4','Shared readout across '+report.selected_original_trigger_ids.join(', ')),
    node('p',s.sample_codes+' original codes and '+s.backgrounds+' fixed backgrounds. Earlier current extends into '+
      s.earlier_support_windows+' of '+s.windows+' windows. Other pulses start within '+s.overlapping_windows+' windows.'),
    node('p','Largest earlier contribution in nominal noise units before and after removing the two decays  '+
      fmt(s.max_earlier_raw_rms)+' → '+fmt(s.max_earlier_projected_rms)+'.'),
    sourceStudyRows(['Background','Population','Raw RMS','Earlier only, projected','Full, projected'],
      report.histories.map((h,i)=>[h.source_id,h.id,range('raw',i),range('earlier_projected',i),range('projected',i)])),
    node('p','Each range covers '+s.order_combinations+' order combinations with unrestricted signal energies. Backgrounds are fixed examples on the same clock. These residuals cannot assign a parent or identify overlap in a measured event.','muted'));
  if(linear)panel.append(node('h4','Local response of the saved three-site fits'),
    sourceStudyRows(['Trigger','Saved RMS','Free energy and onset','All linear terms','Within position and onset bounds','Positive energies'],
      linear.events.map(e=>[e.original_trigger_id,fmt(e.original_rms),fmt(e.energy_and_onset_rms),fmt(e.orthogonal_rms),
        sourceStudyText(e.support?.inside_box),sourceStudyText(e.support?.positive_face)])),
    node('p','Only '+linear.summary.within_box_and_positive+' of '+linear.summary.expected+
      ' constrained linear minima respect the bounds and positive energies. The linear response can extrapolate beyond its valid range. The original fits are unchanged.','muted'));
  return panel;
}
function sourceStudyMeasuredProfiles(artifacts){
  const fits=artifacts.filter(r=>r.binding_status==='bound'&&r.kind==='gegi_measured_position_onset_fit_v1').map(r=>r.summary);
  if(!fits.length)return [];
  const panel=node('section'),rows=[],sites=[],fmt=sourceStudyNumber;
  for(const r of fits){
    const order=r.configuration.interaction_order,tid=r.original_trigger_id;
    const start=r.initialization_source;
    rows.push([tid,start.alternative_index,order.join(' → '),fmt(r.accepted_first_interaction_onset_relative_ns),
      fmt(r.native_weighted_residual_rms),r.accepted_steps+' / '+r.attempted_steps,sourceStudyText(r.optimization_status)]);
    for(const [i,slot] of order.entries()){
      const held=r.energy_face?.held_sites.includes(i),energy=r.accepted_energies_keV?.[i];
      const coordinates=r.accepted_response_status==='available'&&!held&&energy>0?
        r.accepted_free_vector.slice(3*i,3*i+3).map(fmt).join(', '):held?'Held at zero energy':'Unavailable';
      sites.push([tid,slot,r.configuration.cells[slot].join(', '),fmt(energy),coordinates]);
    }
  }
  panel.append(node('h4','Measured positions and first arrival'),
    node('p','Time is relative to each original trigger. Residual RMS uses nominal noise units across all contacts and samples. These local fits leave source position unresolved.','muted'),
    sourceStudyRows(['Trigger','Alternative','Slot order','Arrival (ns)','Residual RMS','Accepted / tried','Stop'],rows),
    sourceStudyRows(['Trigger','Slot','Strip pair','Energy (keV)','Fitted XYZ (mm)'],sites));
  return [panel];
}
function sourceStudyRangeRows(profiles,label,report){
  const fmt=sourceStudyNumber;
  const describe=bands=>bands.map(([a,b])=>a===b?fmt(a):fmt(a)+' – '+fmt(b)).join(' or ')||'None';
  return Object.entries(profiles).map(([ray,nodes])=>{
    const low=nodes[0].distance_mm,high=nodes.at(-1).distance_mm;
    const retained=[],pending=[];
    if(report.region==='both_entire_rays')retained.push([low,high]);
    else report.regions[ray].forEach((entry,i)=>{
      if(entry.status==='undecided'){
        pending.push([nodes[i].distance_mm,nodes[i+1].distance_mm]);
      }else if(entry.distance_mm){
        const [a,b]=entry.distance_mm,last=retained.at(-1);
        if(last&&a<=last[1])last[1]=Math.max(last[1],b);
        else retained.push([a,b]);
      }
    });
    const width=retained.reduce((sum,[a,b])=>sum+(b-a),0);
    return [label,ray,describe(retained),describe(pending),fmt(width)+' / '+fmt(high-low)];
  });
}
function sourceStudyRangeTable(profiles,reports){
  return sourceStudyRows(['Observation','Ray','Retained (mm)','Undecided (mm)','Retained / modeled width (mm)'],
    reports.flatMap(([label,report])=>sourceStudyRangeRows(profiles,label,report)));
}
const observationRoute='/api/workflow/gegi-studies/observations';
const observationMethods={paired:'Paired trigger bounds',cascade:'Cobalt cascade intervals',marginal:'Original marginal bounds',stream:'Continuous readout · Local fit',prediction:'Continuous readout · Whole-record prediction',spatial:'Continuous readout · Cone patterns',mixed:'Continuous readout · Mixed source response',matched:'Cascade intervals · Matched barium background'};
let observationTemplates={},patternSources=new Set(),patternImport=false;
let observationBusy=false,observationReady=false;
function observationControls(){
  const file=$('gegi-observation-file'),list=$('gegi-observation-list');
  file.disabled=observationBusy||!observationReady;
  $('gegi-observation-method').disabled=file.disabled;
  const method=$('gegi-observation-method').value;
  const action=$('gegi-pattern-action');
  const useCards=method==='mixed'&&patternImport&&action.value!=='';
  const supply=useCards&&action.value==='predict';
  $('gegi-pattern-import').hidden=method!=='mixed'||!patternImport;
  action.disabled=$('gegi-pattern-cs').disabled=$('gegi-pattern-co').disabled=observationBusy;
  $('gegi-pattern-cs-label').hidden=$('gegi-pattern-co-label').hidden=!supply;
  $('gegi-pattern-hint').textContent=useCards?
    'Use a cone-pattern or mixed-source file, or choose a matching saved observation. Only its measured cards and clock are reused. Older cone files must match the electronics in the calibrated template.':
    'Choose a mixed-source file, or select a new activity analysis to reuse measured patterns.';
  const patterns=['spatial','mixed'].includes(method);
  const stream=['stream','prediction'].includes(method)||patterns;
  $('gegi-spatial-card').hidden=!patterns;
  $('gegi-mixed-card').hidden=method!=='mixed';
  $('gegi-energy-card').hidden=patterns;
  $('gegi-stream-template').textContent=stream?JSON.stringify(observationTemplates[method],null,2):'';
  $('gegi-stream-format').hidden=!stream;
  $('gegi-matched-format').hidden=$('gegi-observation-method').value!=='matched';
  $('gegi-isolated-format').hidden=stream;
  list.disabled=observationBusy;
  $('gegi-observation-analyze').disabled=observationBusy||!observationReady||!(file.files.length||useCards&&patternSources.has(list.value));
  $('gegi-observation-reopen').disabled=observationBusy||!list.value;
  $('gegi-pattern-export').hidden=!patternSources.has(list.value);
  $('gegi-pattern-export').disabled=observationBusy;
}
function observationExtensions(box,reply){
  if(reply.extensions_error)box.append(node('p',reply.extensions_error,'notice'));
  const rows=reply.extensions;
  if(!rows?.length)return;
  const frames=rows.reduce((n,x)=>n+x.frames,0);
  box.append(sourceStudyDetails('Open continuous recordings · '+frames+' additional ADC frames',panel=>{
    panel.append(node('p','Each row continues a saved recording. Counts are lower bounds. The original estimates and validation cases are unchanged.'),
      sourceStudyRows(['Recording','Extra time (ns)','Frames','Previously committed','Now committed','Total triggers'],
        rows.map(x=>[x.key,sourceStudyNumber(x.stop_ns-x.onset_ns),x.frames,x.previous,x.committed,'Unknown'])));
    for(const x of rows)for(const card of x.added){
      const energy=card.energy_keV==null?'Energy unavailable':sourceStudyNumber(card.energy_keV)+' keV';
      const flags=card.event_energy_flags.map(f=>f.replaceAll('_',' ')).join(', ');
      panel.append(node('p',x.key+' · Trigger '+card.id+' at '+card.trigger_time_ns+' ns · '+energy+(flags?' ('+flags+')':'')));
    }
  }));
}
function showObservationComparisons(panel,data){
  const fmt=sourceStudyNumber;
  const retained=v=>v==null?'Undecided':v?'Retained':'Excluded';
  const outcomes={full_range:'Full range',narrowed:'Narrowed · retained',missed:'Missed distance',
    unavailable:'Unavailable',undecided:'Undecided',point_only:'Point only',background:'Background',off_support:'Off support'};
  const rows=[],activities=[];
  data.groups.forEach((g,i)=>g.rows.forEach(v=>{
    const status=v.status.replaceAll('_',' ');
    if(v.activity){
      const a=v.activity,err=a.errors_Bq;
      activities.push([String(i+1)+(g.overlap||v.shared?' · Shared':''),v.case,
        a.source_mm?a.source_mm.join(', '):'Zero Co',fmt(a.cs_Bq/1000),fmt(a.co_Bq/1000),
        err?fmt(err.cs/1000):'—',err?fmt(err.co/1000):'—',a.truth_supported===false?'Outside support · '+status:status]);
      return;
    }
    const side=v.group==='on_support'?v.side+' · '+fmt(v.distance_mm):v.group.replaceAll('_',' ');
    const error=v.error_mm==null?'—':(v.error_mm>0?'+':'')+fmt(v.error_mm)+(v.wrong_side?' · Wrong side':'');
    const hasRange=v.method!=='stream'&&v.group==='on_support';
    const span=v.radial_width_mm;
    const width=v.full_range?'Full range':span?(span[0]===span[1]?fmt(span[0]):fmt(span[0])+' – '+fmt(span[1])):'—';
    const related=v.related==='open_with_prefix'?'Continuous view open · Prefix only':v.related?'Continuous · '+v.related.replaceAll('_',' '):'';
    rows.push([String(i+1)+(g.overlap||v.shared?' · Shared':''),v.case,observationMethods[v.method],side,status,error,
      outcomes[v.range_outcome],hasRange?retained(v.position_retained)+' / '+retained(v.distance_retained):'—',width,related||'—']);
  }));
  panel.replaceChildren(node('p',data.groups.length+' distinct signal exposure sets · '+(rows.length+activities.length)+' saved analyses'));
  if(activities.length)panel.append(sourceStudyRows(['Exposure set','Case','Co position (mm)','Cs (kBq)','Co (kBq)','Cs error (kBq)','Co error (kBq)','Fit status'],activities),
    node('p','Activity errors use fitted minus configured rates at the configured position or zero Co. Rows with shared clocks are dependent.'));
  if(rows.length){
    panel.append(sourceStudyRows(['Exposure set','Case','Model','True side · mm','Outcome','Range error (mm)',
      'Distance interval','Position / distance','Retained width (mm)','Same exposure'],rows));
    panel.append(node('p','Rows with the same signal clocks share one exposure set. The Shared label flags overlap between sets, including background measurements, or a repeated result. Positive errors place the source farther away. A full range gives no distance resolution. Width bounds include undecided segments in the upper value.'),
      node('p','Only linked results are shown. Different models and repeated exposures cannot be pooled into one accuracy or coverage figure.','muted'));
  }
  if(data.unavailable.length)panel.append(node('p','Validation links unavailable for '+data.unavailable.map(k=>k.slice(0,8)).join(', '),'notice'));
}
async function observationComparisons(){
  if(!$('gegi-held-out').open)return;
  const panel=$('gegi-held-out-rows');
  panel.replaceChildren(node('p','Reading sealed comparisons…'));
  try{showObservationComparisons(panel,await api(observationRoute+'/comparisons'));}
  catch(e){panel.replaceChildren(node('p',e.message,'notice'));}
}
function showSpatialOrigins(rows){
  const total=key=>rows.reduce((n,r)=>n+(r.counts[key]??0),0);
  const n=rows.reduce((n,r)=>n+r.parents,0);
  const degrees=x=>x==null?'Unavailable':x.toFixed(2)+'°';
  const positions=r=>r.source_mm.join(', ')+' → '+r.alternate_mm.join(', ');
  return sourceStudyDetails('How accurately do two fitted cells represent photon interactions?',panel=>{
    panel.append(node('p',n+' comparable calibration records · '+total('paired_geometry')+' with two successive photon interactions and separate collecting cells. Each local source is counted once. The counts describe this calibration sample.'),
      sourceStudyRows(['Other outcomes','Records'],[
        ['Incomplete attribution',total('incomplete_ancestry')],['Several photons',total('multiple_photons')],
        ['One interaction origin',total('single_origin')],['More than two origins',total('multiple_origins')],
        ['Nonconsecutive steps or a gap',total('nonconsecutive_or_gap')],['Charge split across cells',total('split_collection')],
        ['Other or unavailable',n-['paired_geometry','incomplete_ancestry','multiple_photons','single_origin','multiple_origins','nonconsecutive_or_gap','split_collection'].reduce((a,k)=>a+total(k),0)]]),
      node('p','Endpoints are detector-local coordinates in mm. Shift is the change in opening angle between source endpoints at fixed interaction points. Error is the change from fitting those points at the original source. The remaining columns isolate the strip centers with true depth and the fitted depth with true lateral coordinates.'),
      sourceStudyRows(['Source → alternate (mm)','Paired / total','Weighted share','Shift','Error','Centers only','Depth only'],
        rows.map(r=>[positions(r),(r.counts.paired_geometry??0)+' / '+r.parents,(100*r.fraction).toFixed(2)+'%',
          ...['lever_deg','error_deg','fixed_xy_error_deg','fitted_z_error_deg'].map(k=>degrees(r.medians[k]))])),
      node('p','Angles are weighted medians for the paired subset. The simulation supplies the reference order and cells for this diagnostic. The estimates omit order ambiguity and energy error. These values cannot establish distance accuracy.'));
    if(rows.every(r=>r.transverse)){
      const summary=rows.map(r=>r.transverse);
      const sum=f=>summary.reduce((a,v)=>a+f(v),0);
      panel.append(node('h4','Within-strip reconstruction'),
        node('p','The fit uses all 34 voltage traces and keeps the measured energies, depths and onset fixed. Each transverse coordinate can move by up to 40% of a strip pitch. The two axes use separate responses, with no joint correction.'),
        node('p',sum(v=>v.estimated)+' of '+sum(v=>v.n)+' reference pairs estimated · '+
          sum(v=>v.counts.improved??0)+' smaller errors · '+sum(v=>v.counts.worse??0)+' larger · '+
          sum(v=>v.counts.equal??0)+' unchanged · '+sum(v=>v.n-v.estimated)+' unavailable. '+
          sum(v=>v.boundary)+' reached a displacement limit and remain in the comparison.'),
        sourceStudyRows(['Source (mm)','Estimated / paired','At limit','Shift','Center error','Within-strip error','Improved share'],
          rows.map(r=>{
            const t=r.transverse,m=t.medians;
            return [r.source_mm.join(', '),t.estimated+' / '+t.n,t.boundary,degrees(m.shift_deg),
              degrees(m.before_deg),degrees(m.after_deg),t.estimated_mass?(100*(t.mass.improved??0)/t.estimated_mass).toFixed(2)+'%':'Unavailable'];
          })),
        node('p','Each row compares the same estimated pairs before and after correction. The share uses the original calibration weights. Smaller angular errors on this subset do not measure source localization on independent data.'));
    }
  });
}
function showAngularCenters(result){
  const {rows,points,counts}=result;
  const point=i=>points[i].side+' '+points[i].distance_mm.toFixed(2)+' mm';
  const view=['A','B−','B+'];
  return sourceStudyDetails('Can the measured cones separate the four source positions?',panel=>{
    panel.append(node('p','Calibration means with no counting fluctuations · '+(1000*result.seconds).toFixed(3)+' ms per view · '+
      (result.co_Bq/1000).toFixed(2)+' kBq of Co-60 · '+Math.round(result.mean_ba_per_s)+' initial Ba decays/s averaged over each view.'),
      node('p',counts.triggers+' known isolated first triggers · '+counts.center+' complete cone sets at strip centers · '+
        counts.transverse+' within strips. Each trigger contributes once. We keep intersections with either segment, both or neither, and incomplete geometry.'),
      sourceStudyRows(['Reconstruction','Model input','Possible positions with positive Co','Ba alone','Zero mean cells'],rows.map(r=>[
        r.model==='center'?'Strip centers':'Within strips',point(r.source),
        r.undecided?'Unresolved':r.positive.map(point).join(' · ')||'None',
        r.background?'Allowed':r.undecided?'Unresolved':'Excluded',
        r.empty_cells.map(([j,label])=>view[j]+' / '+label).join(', ')||'None'])),
      node('p','Both rates vary inside the '+(100*result.confidence).toFixed(0)+'% simultaneous calibration bounds. If Ba alone fits, these data cannot establish a Co position. A zero in a finite calibration sample can make a position appear unique.'),
      node('p','Both reconstructions share the same measurements. These comparisons use exact model means. Distance errors require independent observations.'));
    if(result.validation){
      const v=result.validation;
      const n=v.rows[0].counts.map(list=>list.reduce((a,b)=>a+b,0));
      const name=r=>r.model==='center'?'Strip centers':'Within strips';
      const candidate=f=>f.error_mm==null?'No Co location':point(f.point)+' ('+(f.error_mm>0?'+':'')+f.error_mm.toFixed(2)+' mm)';
      const rates=f=>f.co_Bq==null?'Undetermined':(f.co_Bq/1000).toFixed(2)+' / '+(f.mean_ba_per_s/1000).toFixed(2);
      panel.append(node('h4','Independent simulation · one shared exposure'),
        node('p','Source revealed after both estimates were saved · '+point(v.source)+'. Known first triggers in A, B− and B+ · '+n.join(' / ')+'. Unknown currents · '+v.rows[0].unknown.join(' / ')+'.'),
        sourceStudyRows(['Method','Nominal position (signed range error)','Co / Ba (thousand decays/s)','Positive Co allowed at','Ba alone','True endpoint allowed'],
          v.rows.map(r=>[name(r),r.best.map(candidate).join(' · ')||'No nominal support',r.best.map(rates).join(' · ')||'Unavailable',
            r.undecided?'Unresolved':r.positive.map(point).join(' · ')||'None',
            r.background?'Allowed':r.undecided?'Unresolved':'Excluded',r.retains==null?'Unresolved':r.retains?'Yes':'No'])),
        node('p','The nominal fit uses known triggers only. The allowed positions include finite calibration, unknown currents and counting fluctuations. One exposure cannot measure accuracy or interval coverage.'),
        sourceStudyRows(['Method','Pose','Neither','Left only','Right only','Both','Other'],
          v.rows.flatMap(r=>r.counts.map((cells,j)=>[name(r),view[j],...cells]))));
    }
  });
}
function showMixedWindows(result){
  const {rows,median_rms_V:medians}=result;
  const view=['A','B−','B+'];
  const ms=ns=>(ns/1e6).toFixed(3)+' ms';
  const rms=v=>v==null?'Unavailable':(v*1e6).toFixed(2)+' µV';
  const reason=Object.entries(result.unavailable).map(([k,n])=>n+' '+k.replaceAll('_',' ')).join(' · ');
  return sourceStudyDetails('Mixed Co and Ba on a continuous clock',panel=>{
    panel.append(node('p','Same decays as the isolated angular observation · '+ms(result.exposure_ns)+' exposure per view · '+ms(result.live_ns)+' including the readout tail. An open view ends before the first missing current. Its full count remains unknown.'),
      sourceStudyRows(['Pose','Readout through','Confirmed triggers','Full count','Rejected rises','Missing currents'],
        rows.map((r,i)=>[view[i],ms(r.stop_ns)+(r.status==='open'?' · open':' · complete'),r.committed,r.count??'Unknown',r.rejected,r.missing])),
      node('h4','Interaction positions from measured waveforms'),
      sourceStudyRows(['Pose','One cell','Two cells','Unavailable','Fits at a limit'],
        rows.map((r,i)=>[view[i],r.single,r.double,r.other,r.boundary])),
      node('p','Each fit allows two residual voltages per contact. Median waveform RMS over fitted allocations · one cell '+rms(medians[0])+' · two cells '+rms(medians[1])+' · nominal noise '+rms(result.sigma_V)+'. The fits estimate interaction sites inside the crystal. Source distance remains unresolved.'));
    if(reason)panel.append(node('p','Unavailable · '+reason+'.'));
    if(result.prediction){
      const p=result.prediction;
      const names=p.complete.map(i=>view[i]).join(' / ');
      panel.append(node('h4','Source distance from continuous records'),
        node('p','For each confirmed trigger, the measured cones may intersect neither candidate segment, one segment or both. Other includes every trigger without a complete cone set. The model uses all five totals together.'),
        sourceStudyRows(['Pose','Neither','Left only','Right only','Both','Other'],p.counts.map((values,i)=>[view[i],...values])));
      if(p.regions){
        panel.append(node('p',p.complete.length<3?'Full three-view estimate unavailable. Only '+names+' constrains the outer range. The two-ray model still requires calibration support in every view. A retained distance may have no physical completion.':'All three views contribute to the range calculation.'),
          sourceStudyRangeTable(p.profiles,[[names,p]]),
          node('p',(p.background?'Ba alone remains possible. ':'')+'The comparison uses rank '+p.rank+' of '+p.blocks+' reserved groups and a maximum standardized discrepancy of '+p.threshold.toFixed(3)+'. Reference positions outside the training domain in A, B− and B+ · '+p.outside.join(' / ')+'. These limits have no independent coverage measurement.'));
      }else panel.append(node('p','All three views are incomplete. No full-record estimate is available.'));
    }
    panel.append(node('h4','Separate check using the simulated current history'),
      sourceStudyRows(['Pose','Unique samples','Earlier voltage above one code','Prediction RMS'],
        rows.map((r,i)=>[view[i],r.codes,r.carried,rms(r.history_rms_V)])),
      node('p','This check includes all earlier currents on the same clock. It uses simulation information withheld from the fits. These readings add no independent trial.'));
  });
}
function showSpatialCalibration(reply){
  const section=$('gegi-spatial'),box=$('gegi-spatial-rows');
  const rows=reply.spatial;
  section.hidden=!reply.spatial_error&&!rows?.length;
  box.replaceChildren();
  if(reply.spatial_error)box.append(node('p',reply.spatial_error,'notice'));
  if(!rows?.length)return;
  const pct=value=>(100*(value??0)).toFixed(3)+'%';
  const label=r=>r.side+' · '+['A','B−','B+'][r.pose];
  const ranges=rows[0].radius_mm.map(x=>x.toFixed(2)+' mm');
  if(reply.spatial_angular)box.append(showAngularCenters(reply.spatial_angular));
  if(reply.spatial_mixed)box.append(showMixedWindows(reply.spatial_mixed));
  if(reply.spatial_origins?.length)box.append(showSpatialOrigins(reply.spatial_origins));
  const cal=reply.spatial_calibration;
  if(cal){
    const result=side=>cal.possible[side]?'Zero gain allowed':'Inconclusive';
    box.append(node('h4','Finite calibration · '+(100*cal.confidence).toFixed(1)+'% simultaneous bounds'),
      node('p','Left ray · '+result('left')+'. Right ray · '+result('right')+'.'),
      node('p','Each ray is checked separately. Zero gain is possible if the same vertex distribution can follow each center judgment for near cobalt, far cobalt and initial barium. This check is specific to the recorded categories.'),
      node('h4','Fixed calibration sample'));
  }
  box.append(node('p','Known ray · '+ranges.join(' versus ')+'. Each row compares two cobalt calibrations, conditional on a known isolated first trigger. The same decay can supply several alternatives but contributes its weight only once.'),
    node('p','Total variation measures separation between the two distributions. Zero means they coincide. The joint column adds the fitted vertex to the detector-center comparison. The last column gives a lower bound on that gain when unresolved currents can produce any outcome.'),
    sourceStudyRows(['Ray and pose','Center','Joint','Gain','Gain floor'],
      rows.map(r=>[label(r),pct(r.center),pct(r.joint),pct(r.added),pct(r.gain_floor)])),
    node('p','These results share calibration data. Sampling error, mixed signals and continuous trigger overlap are outside this comparison. The gain does not measure distance accuracy.'),
    sourceStudyDetails('Which endpoint has the smaller angular residual?',panel=>{
      panel.append(node('p','A preference requires every retained cone to agree. Ties and opposing orders stay ambiguous. Unavailable includes triggers without a complete geometry. The same rule applies to initial barium.'),
        sourceStudyRows(['Ray and pose','Calibration','Triggers','Near','Far','Ambiguous','Unavailable'],
          rows.flatMap(r=>['near','far','background'].map((key,i)=>{
            const p=r.vertex[key];
            return [label(r),['Near Co','Far Co','Initial Ba'][i],r.triggers[i],pct(p.near),pct(p.far),pct(p.ambiguous),pct(p.unavailable)];
          }))));
    }));
}
async function observationInventory(selected){
  const v=await api(observationRoute);
  const extra=$('gegi-open-readouts');
  extra.replaceChildren();
  observationExtensions(extra,v);
  showSpatialCalibration(v);
  if($('gegi-held-out').open)observationComparisons();
  observationReady=v.ready;
  patternSources=new Set(v.saved.filter(x=>x.method==='mixed'||x.method==='spatial').map(x=>x.id));
  patternImport=!!v.activity_fit_template;
  const patternAction=$('gegi-pattern-action');
  patternAction.querySelector('[value="predict"]').disabled=!!v.activity_only;
  if(!patternImport||v.activity_only&&patternAction.value==='predict')patternAction.value='';
  observationTemplates={stream:v.stream_template,prediction:v.prediction_template,spatial:v.spatial_template,mixed:v.mixed_template};
  $('gegi-compact-fit').hidden=!v.activity_only;
  $('gegi-compact-common').hidden=!v.common_only;
  $('gegi-supplied-rates').hidden=!!(v.activity_only||v.common_only);
  $('gegi-mixed-export').hidden=!!(v.activity_only||v.common_only);
  $('gegi-fit-input').hidden=!!v.activity_only||!v.activity_fit_template;
  $('gegi-fit-unavailable').hidden=!!v.activity_fit_template;
  $('gegi-fit-template').textContent=v.activity_fit_template?JSON.stringify(v.activity_fit_template,null,2):'';
  const delays=$('gegi-cs-delay-reference');
  delays.replaceChildren();
  if(v.cs_delay_reference)delays.append(showCsDelay(v.cs_delay_reference,v.cs_delay_reference.cs_Bq));
  if(v.blank){
    $('gegi-blank-clocks').textContent='Blank exposures · '+v.blank.exposures.join(' / ');
    $('gegi-blank-template').textContent=JSON.stringify({seconds:v.blank.seconds,transfer:v.blank.transfer,
      signal_exposures:['signal-A','signal-B-minus','signal-B-plus']},null,2);
  }
  const method=$('gegi-observation-method'),previous=method.value;
  options(method.id,v.methods.map(id=>({id,label:observationMethods[id]})));
  if(v.methods.includes(previous))method.value=previous;
  options('gegi-observation-list',[{id:'',label:'Choose a result'},...v.saved.map(x=>({id:x.id,
    label:new Date(x.created).toLocaleString()+' · '+observationMethods[x.method]+' · '+x.observed.join(' / ')+' · '+x.id.slice(0,8)}))]);
  if(selected)$('gegi-observation-list').value=selected;
  if(!selected)$('gegi-observation-status').textContent=v.ready?
    'Calibration linked. Choose a JSON file up to 2 MiB or open a saved result.':
    'New observations need the separate three-view calibration. Saved results can still be opened.';
}
function observationValidation(box,point,evidence){
  const row=evidence.case,stream=evidence.stream,fmt=sourceStudyNumber;
  const signed=x=>x==null?'—':(x>0?'+':'')+fmt(x);
  const distance=x=>x==null?'—':fmt(x);
  box.append(node('h5','Held-out comparison · '+row.id));
  if(row.group==='background'){
    box.append(node('p','Only the initial barium background was present. A cobalt position error is undefined.'));
    return;
  }
  if(row.group==='off_support'){
    box.append(node('p','The configured position falls outside the two calibrated rays.'));
    return;
  }
  if(row.point==='interval_only'){
    const status=v=>v==null?'Undecided':v?'Retained':'Excluded';
    box.append(sourceStudyRows(['Configured side','Distance (mm)','Position','Distance on either ray'],
      [[row.side,fmt(row.distance_mm),status(row.position_retained),status(row.distance_retained)]]));
    if(row.full_range)box.append(node('p','Every modeled distance remains possible. This observation gives no distance resolution.'));
    const clock=evidence.continuous;
    if(clock){
      const counts=clock.counts.map((n,i)=>n==null?clock.committed[i]+' committed, total unknown':n);
      box.append(node('p','Continuous readout of the same exposure · A / B− / B+ · '+counts.join(' / ')));
      if(clock.choices.length)box.append(sourceStudyRows(['Continuous fit','Side','Distance (mm)','Range error (mm)','Position error (mm)'],
        clock.choices.map(v=>[v.status.replaceAll('_',' '),v.side,fmt(v.distance_mm),signed(v.distance_error_mm),fmt(v.position_error_mm)])));
      else box.append(node('p',clock.status==='open_observation'?
        'An incomplete electrode signal leaves the full continuous distance unavailable.':
        'Continuous estimate · '+clock.status.replaceAll('_',' ')));
      box.append(node('p','Both readouts use the same simulated decays and count as one validation case.','muted'));
    }
    return;
  }
  const best=point.best.length===1?point.best[0]:null;
  const rows=[['Configured source',row.side,fmt(row.distance_mm),'—','—'],
    ['Isolated first triggers',best?.source_mm?best.side:row.point,distance(best?.distance_mm),
      signed(row.error_mm),distance(row.position_error_mm)]];
  if(stream){
    rows.push(['Full continuous record','Unavailable','—','—','—']);
    for(const v of stream.choices)rows.push(['Continuous prefix · '+v.status.replaceAll('_',' '),v.side,
      distance(v.distance_mm),signed(v.error_mm),distance(v.position_error_mm)]);
    if(!stream.choices.length)rows.push(['Continuous prefix',stream.status.replaceAll('_',' '),'—','—','—']);
  }
  box.append(sourceStudyRows(['Measurement','Side','Range (mm)','Signed range error (mm)','Position error (mm)'],rows));
  if(row.full_range)box.append(node('p','The isolated interval retains the entire modeled distance range. It gives no distance resolution in this case.'));
  if(stream){
    const ends=Object.entries(stream.horizons).map(([i,h])=>['A','B−','B+'][i]+' at '+fmt(h.watermark_ns/1e6)+' ms').join(', ');
    const reason=stream.missing_status.map(s=>s==='step_limit'?'charge drift reached its step limit':s.replaceAll('_',' ')).join(', ');
    box.append(node('p','The continuous recording stopped early for '+ends+' ('+reason+'). Recorded trigger counts for A / B− / B+ are '+
      stream.counts.map((n,i)=>n==null?stream.committed[i]+' committed, total unknown':n).join(' / ')+
      '. The prefix estimate uses only the available signal. Both readouts share this one exposure.','muted'));
  }
  box.append(node('p','Source coordinates were compared after the estimate was sealed. Positive range error means the estimate lies farther from the detector.','muted'));
}
function showPrediction(box,r,reply){
  const fmt=sourceStudyNumber;
  const status={open_observation:'Incomplete recording · Distance unavailable',supported:'Conditional distance ranges',
    background_permitted:'Barium alone remains possible',outside_support:'Outside the training range · Distance unavailable',
    undecided:'Unresolved projection',no_compatible_fit:'No compatible solution within the calibrated model'};
  box.replaceChildren(node('h4',status[r.status]));
  box.append(sourceStudyRows(['View','Committed triggers','Total triggers','Missing signal onsets (ns)'],
    r.views.map((v,i)=>[['A','B−','B+'][i],v.committed,v.count??'Unknown',v.missing.map(m=>m.onset_ns).join(', ')||'—'])));
  if(r.labels){
    box.append(node('h5','Measured cone patterns · confirmed triggers'),
      sourceStudyRows(['View','Neither','Left only','Right only','Both','Other'],
        r.views.map((v,j)=>[['A','B−','B+'][j],...v.patterns])),
      node('p','Each accepted trigger enters one column. The model compares complete records. Open counts are lower bounds.'));
  }
  if(r.regions){
    box.append(sourceStudyRangeTable(r.profiles,[['Whole records',r]]),
      node('p','Only rates inside the training range of every view are evaluated. Undecided segments need additional support. A full range gives no distance resolution.'),
      node('p','The cutoff uses rank '+r.rank+' of '+r.blocks+' simulated clock groups. Changes in response, activity or missing currents can affect retention. Experimental coverage is unknown.','muted'));
    const interval=([lo,hi],scale=1)=>fmt(lo/scale)+' – '+(hi==null?'∞':fmt(hi/scale));
    const rates=Object.entries(r.regions).flatMap(([ray,rows])=>rows.filter(v=>v.distance_mm).map(v=>
      [ray,interval(v.distance_mm),interval(v.co_Bq,1000),interval(v.ba_initial_per_s),
        v.unavailable_mean_upper.map(n=>n==null?'—':fmt(n)).join(' / ')]));
    if(rates.length)box.append(sourceStudyDetails('Activity ranges within each segment',panel=>{
      panel.append(node('p','Each column is projected separately. Endpoints need not occur together. The final column bounds the mean number of missing inputs under the response model.'),
        sourceStudyRows(['Ray','Distance (mm)','Co (kBq)','Initial Ba decays/s','Missing inputs · A / B− / B+'],rates));
    }));
    box.append(sourceStudyDetails('Whole-record calibration',panel=>{
      panel.append(sourceStudyRows(['View','Coordinate','Projection','Record SD','Calibration SD','Combined scale'],
        r.projections.flatMap((v,j)=>v.coordinates.map((name,i)=>[['A','B−','B+'][j],name,fmt(v.projected[i]),
          fmt(v.observation_sd[i]),fmt(v.calibration_sd[i]),fmt(v.scale[i])]))),
        node('p','Values are in equivalent input counts. SD denotes standard deviation. The two spread estimates set the scale of the comparison.'));
      r.projections.forEach((v,j)=>{if(v.outside.length)panel.append(node('p',['A','B−','B+'][j]+
        ' · Reference conditions outside the training range retained in the ranking · '+v.outside.join(', '),'notice'));});
    }));
  }else{
    box.append(node('p','Committed triggers give lower bounds. The full three-view interval is unavailable.'));
    const outer=r.completion_envelope;
    if(outer){
      const views=outer.complete_views.map(i=>['A','B−','B+'][i]).join(' / ');
      box.append(node('h5','Limits from complete views · '+views),
        sourceStudyRows(['Complete views','Ray','Still possible (mm)','Undecided (mm)','Width / modeled width (mm)'],
          sourceStudyRangeRows(outer.profiles,views,outer)),
        node('p','This calculation allows any missing record and keeps the training limits of all three views. Only the complete views constrain the measured response. Remaining distances may still be incompatible with a physical continuation. These limits are excluded from validation scores.','muted'));
    }
  }
  if(reply.validation_error)box.append(node('p',reply.validation_error,'notice'));
  if(reply.validation)observationValidation(box,null,reply.validation);
  box.append(sourceStudyDetails('Saved continuous measurement and calibration',panel=>{
    panel.append(node('pre',JSON.stringify({folder:'.local/gegi-observations/'+r.id,
      observation_sha256:r.observation_sha256,calibration_sha256:r.calibration.sha256,
      prediction_sha256:r.prediction.sha256,solver_sha256:r.producer.sha256},null,2)));
  }));
}
function showStreamObservation(box,r,reply){
  const fmt=sourceStudyNumber;
  const status={open_observation:'Incomplete recording · Distance unavailable',unidentified:'Position unresolved',
    extrapolated:'Extrapolation beyond the calibration',local_fit:'Local continuous fit',ambiguous:'Multiple minima',
    no_cobalt:'Zero fitted cobalt activity · Distance unavailable'};
  box.replaceChildren(node('h4',status[r.status]||'Continuous readout'));
  box.append(sourceStudyRows(['View','Committed triggers','Total triggers','Missing signal onsets (ns)'],
    r.views.map((v,i)=>[['A','B−','B+'][i],v.committed,v.count??'Unknown',v.missing.map(m=>m.onset_ns).join(', ')||'—'])));
  if(r.best.length){
    box.append(sourceStudyRows(['Result','Side','Source x, y, z (mm)','Distance (mm)','Co (Bq)','Initial Ba decays/s'],
      r.best.map(v=>[status[v.status],v.source_mm?v.side:'—',v.source_mm?.map(fmt).join(', ')??'—',
        fmt(v.distance_mm),fmt(v.co_Bq),fmt(v.ba_initial_per_s)])));
    if(r.best.some(v=>v.status==='extrapolated'))box.append(node('p','The fitted input rates for at least one view fall outside the calibrated range. Treat extrapolated distances as unresolved.','notice'));
    box.append(node('p','The three views share the same fitted rates. This local response model has no calibrated distance interval.','muted'));
  }else if(r.status==='open_observation'){
    box.append(node('p','A missing signal interrupts at least one view. Committed triggers give lower bounds. The fit needs all three full recordings.'));
  }
  if(reply.validation_error)box.append(node('p',reply.validation_error,'notice'));
  if(reply.validation){
    const row=reply.validation.case;
    box.append(node('h5','Held-out comparison · '+row.id));
    if(row.group==='background')box.append(node('p','Barium only. No cobalt distance was configured.'));
    else if(row.group==='off_support')box.append(node('p','The source is outside the two modeled rays.'));
    else{
      box.append(sourceStudyRows(['Configured side','Distance (mm)','Signed range error (mm)','Position error (mm)'],
        [[row.side,fmt(row.distance_mm),fmt(row.error_mm),fmt(row.position_error_mm)]]));
      if(row.error_mm==null)box.append(node('p','This case has no unique distance estimate and stays in the validation count.'));
      else box.append(node('p',(row.extrapolated?'This error is reported separately for extrapolation. ':'')+
        'A positive range error places the fitted source farther from the detector.'));
    }
  }
  box.append(sourceStudyDetails('Saved continuous measurement and calibration',panel=>{
    panel.append(node('pre',JSON.stringify({folder:'.local/gegi-observations/'+r.id,
      observation_sha256:r.observation_sha256,calibration_sha256:r.calibration.sha256,solver_sha256:r.solver.sha256},null,2)));
  }));
}
function showCsDelay(data,rate){
  const fmt=sourceStudyNumber,pct=p=>fmt(100*p)+'%',names=['A','B−','B+'];
  return sourceStudyDetails('New Cs-137 families at '+fmt(rate/1000)+' kBq',panel=>{
    panel.append(node('p','For the full planned exposure, the estimated chance of any germanium energy deposit from a new Cs-137 family across all three views is '+
      pct(data.combined.probability)+'. The simultaneous '+pct(data.confidence)+' upper bound is '+pct(data.combined.upper)+'.'),
      sourceStudyRows(['View','Source relative to detector (mm)','Simulated decays','Families early enough','Chance of any deposit','Upper bound'],
        data.views.map((v,i)=>[names[i],v.source_mm.join(', '),String(v.parents),String(v.early),pct(v.probability),pct(v.upper)])),
      node('p','Each family counts once at its earliest deposit. The estimate averages over birth times and includes the readout tail. The upper bound allows every early family to contribute. It covers finite simulation statistics only. A deposit may leave all triggers unchanged.'));
  });
}
function showMixedResponse(box,r){
  const names=['A','B−','B+'],head=['Neither','Left only','Right only','Both','Other'];
  const fmt=v=>v==null?'—':v.toFixed(2);
  const source=k=>k==='initial_ba'?'Ba alone':'Co at ('+r.positions_mm[k].join(', ')+') mm';
  if(r.activity_fit){
    const fit=r.activity_fit;
    box.replaceChildren(node('h4','Joint Cs-137 and Co-60 activity fits'),
      node('p','Cs-137 in secular equilibrium supplies the initial Ba-137m inventory and new Cs families. Each row fits one pair of activities across all three views using the common readout.'),
      sourceStudyRows(['View','Settled time (ms)','Pending',...head],r.views.map((v,i)=>[
        names[i],fmt(v.stop_ns/1e6),v.pending_ids.length,...v.patterns])));
    if(fit.missing_views.length){
      box.append(node('p','No settled time for '+fit.missing_views.map(i=>names[i]).join(', ')+'. Joint activity fit unavailable.'));
      return;
    }
    const labels={interior:'Interior',boundary:'Training boundary',solver_failed:'Solver failed',no_reference_support:'Outside support'};
    const location=v=>v.point?source(v.point):'Zero Co';
    box.append(sourceStudyRows(['Model','Cs-137 (kBq)','Co-60 (kBq)','Max residual (counts)','Fit status'],
      fit.solutions.map(v=>[location(v),v.cs_Bq==null?'—':fmt(v.cs_Bq/1000),v.co_Bq==null?'—':fmt(v.co_Bq/1000),
        fmt(v.maximum),labels[v.status]])),
      node('p','Each local fit minimizes the largest absolute count residual across all training banks and categories. A boundary marks a limit of the simulated inputs. These comparisons have no calibrated confidence level or source classification threshold.'),
      sourceStudyDetails('Residuals by training bank',panel=>{
        panel.append(sourceStudyRows(['Model','View','Bank',...head,'All currents available'],fit.solutions.flatMap(v=>
          (v.banks||[]).map(x=>[location(v),names[x.pose],x.key,...x.residual.map(fmt),fmt(100*x.no_unknown)+'%']))),
          node('p','Each residual is the observed count minus its fitted mean over the settled interval. Availability covers the full simulated window.'));
      }));
    return;
  }
  box.replaceChildren(node('h4','Mixed source response at supplied activities'),
    node('p','Co · '+fmt(r.co_Bq/1000)+' kBq · Initial Ba · '+fmt(r.ba_initial_per_s/1000)+' thousand decays/s. Each row uses the same clocks for the observation and the calibration. These are forward predictions. No source position is selected.'),
    sourceStudyRows(['View','Input limit (ms)','Compared through (ms)','Committed','Pending',...head],r.views.map((v,i)=>[
      names[i],v.watermark_ns==null?'Complete':fmt(v.watermark_ns/1e6),fmt(v.stop_ns/1e6),v.committed,v.pending_ids.length,...v.patterns])),
    node('p','Only settled trigger times enter the comparison. Pending marks stay in the saved input. Each calibration bank keeps its own background and electronic noise. Values outside training support are marked as extrapolated.'));
  if(r.cs_clock){
    const b=r.cs_clock;
    box.append(node('h5','Cs-137 in secular equilibrium'),
      node('p','The supplied '+sourceStudyNumber(b.cs_Bq/1000)+' kBq of Cs-137 sets the initial Ba-137m rate and the rate of new Cs families.'),
      sourceStudyRows(['Expected Ba-137m decays per view','During exposure','During the readout tail'],
        [['Initial inventory',sourceStudyNumber(b.initial_deaths),'Input stopped'],
         ['New Cs-137 families',sourceStudyNumber(b.new_by_stop),sourceStudyNumber(b.new_in_tail)]]),
      node('p','The original count and prefix comparisons assume no current from new Cs families. The common readout is shown separately when available.'));
    if(r.new_family_deposits)box.append(showCsDelay(r.new_family_deposits,b.cs_Bq));
    if(r.cs_readout)box.append(sourceStudyDetails('Common readout with new Cs-137 currents',panel=>{
      const d=r.cs_readout;
      if(d.status==='different_rates'){
        panel.append(node('p','Available at Cs-137 '+fmt(d.cs_Bq/1000)+' kBq and Co-60 at zero or '+fmt(d.co_Bq/1000)+' kBq. No rate extrapolation.'));
        return;
      }
      const label=v=>v.point?source(v.point):'Cs with initial Ba';
      const residual=(bank,v)=>Math.max(...v.mean.map((x,i)=>Math.abs(x-r.views[bank.pose].patterns[i])));
      if(d.support){
        const range=pair=>pair?pair.map(x=>fmt(x/1000)).join(' to '):'Unavailable';
        panel.append(node('p','The training clocks cover Cs-137 from '+range(d.support.cs_Bq)+' kBq for the zero-Co control. The table shows positive Co-60 support at the supplied Cs activity. These limits describe simulated arrivals only.'),
          sourceStudyRows(['Co location','Positive Co-60 support (kBq)'],
            Object.entries(d.support.positive_co_Bq).map(([key,pair])=>[source(key),range(pair)])));
      }
      panel.append(node('p','Mean counts over each settled interval, conditional on available currents. Changes use the same initial Ba, cobalt, noise and schedule weights. Columns follow the measured angular patterns.'),
        sourceStudyRows(['View','Training bank','Source',...head,'Total change','Max absolute residual','All currents available'],d.banks.flatMap(bank=>
          bank.predictions.map(v=>[names[bank.pose],bank.key,label(v),
            ...(v.mean?v.mean.map(fmt):['Outside support','—','—','—','—']),
            v.mean?fmt(v.delta.reduce((a,b)=>a+b,0)):'—',v.mean?fmt(residual(bank,v)):'—',fmt(100*v.no_unknown)+'%']))),
        node('p','The largest absolute difference between measured and mean counts uses all five categories in this view. It has no calibrated decision threshold.'),
        node('p',d.counts.changed_schedules+' training clocks with new currents, '+d.counts.reused_schedules+' unchanged. Availability refers to the full simulated window. Shared clocks preserve dependence between positions. The original decision limits apply only to the original model.'));
      if(new Set(d.banks.map(bank=>bank.pose)).size<3){
        panel.append(node('p','Three-view comparison unavailable because at least one view has no settled interval.'));
        return;
      }
      panel.append(sourceStudyRows(['Source','Maximum across the three views (counts)'],
        d.banks[0].predictions.map((v,j)=>[label(v),d.banks.every(bank=>bank.predictions[j].mean)?
          Math.max(...d.banks.map(bank=>residual(bank,bank.predictions[j]))).toFixed(4):'Outside support'])));
    }));
  }
  if(!(r.banks||r.cs_readout.banks).length)box.append(node('p','No view has a settled interval yet. The original records remain open.'));
  if(r.views.some(v=>v.radial?.length||v.missing_radial_ids?.length)){
    box.append(sourceStudyDetails('Measured cone crossings by trigger',panel=>{
      const rows=[];
      r.views.forEach((view,i)=>{
        for(const card of view.radial||[]){
          for(const hit of card.intersections){
            const x=hit.interval_mm||hit.roots_mm;
            rows.push([names[i],card.id,fmt(card.trigger_time_ns/1e3),hit.mode_index,hit.order_index,hit.side,
              x.map(v=>String(v)).join(hit.interval_mm?' to ':', ')]);
          }
        }
        for(const id of view.missing_radial_ids||[])rows.push([names[i],id,'—','—','—','—','Label only']);
      });
      panel.append(node('p','Radii are measured from the world origin. Rows with the same view and trigger ID are alternatives for one trigger. The crossings describe geometry. They cannot establish the source distance.'),
        sourceStudyRows(['View','ID','Time (µs)','Mode','Order','Ray','World radii (mm)'],rows));
    }));
  }
  if(r.prefix_check||r.ba_clock_check){
    const byView=(point,pose)=>{
      const check=point==='initial_ba'?r.ba_clock_check:r.prefix_check;
      if(!check)return 'No reference';
      if(check.status==='different_rates')return 'Rate differs';
      const view=r.views[pose];
      if(!view.stop_ns)return 'No settled time';
      const rows=check.rows.filter(v=>v.pose===pose&&v.point===point);
      if(!rows.length)return 'No reference';
      const count=rows.filter(v=>v.within).length;
      const label=count===rows.length?'Within limit':count===0?'Outside limit':'Banks disagree';
      return view.status==='open'?label+' (partial)':label;
    };
    if(r.prefix_check?.status==='compared'&&r.ba_clock_check?.status==='compared'&&r.views.every(v=>v.stop_ns>0)){
      const inside=(check,point)=>r.banks.every(b=>check.rows.some(v=>v.point===point&&v.bank===b.key&&v.within));
      const points=r.points.filter(p=>p!=='initial_ba');
      const count=points.filter(p=>inside(r.prefix_check,p)).length;
      const blank=inside(r.ba_clock_check,'initial_ba');
      const support=r.views.some(v=>v.status==='open')?'Over the settled portions of the three views':'Over the three full views';
      box.append(node('p',support+', '+count+' of '+points.length+' cobalt positions stay within every reference limit. '+
        (blank?'Barium alone stays within every limit.':'Barium alone exceeds at least one limit.')+
        (blank&&count?' These counts cannot distinguish the mixture from barium alone.':'')));
    }
    box.append(node('h5','Reference comparisons by view'),
      sourceStudyRows(['Source',...names],r.points.map(point=>[source(point),...names.map((_,pose)=>byView(point,pose))])),
      node('p','Each cell compares the same settled time interval. Both B+ banks must agree for a shared result. The rows share noise and background. They cannot be counted as independent tests. Distance at unknown activity remains undetermined.'));
  }
  for(const [check,blank] of [[r.prefix_check,false],[r.ba_clock_check,true]]){
    if(check?.status==='different_rates'){
      const model=blank?'The Ba-only comparison':'The mixed comparison';
      const co=blank?'':fmt(check.reference_rates[0]/1000)+' kBq of Co and ';
      box.append(node('p',model+' is available only at '+co+check.reference_rates[1]+' initial Ba decays/s.'));
    }
    if(check?.status!=='compared')continue;
    const title=blank?'Cumulative counts with Ba alone':'Cumulative counts at the reference activities';
    box.append(sourceStudyDetails(title,panel=>{
      const meaning=blank?'This comparison sets Co to zero at the same initial Ba rate.':'This comparison uses the supplied Co and initial Ba rates.';
      panel.append(node('p',meaning+' Each row shows the largest absolute difference in cumulative triggers across the five classes and all settled times. Rank '+check.rank+' of '+check.groups+' reserved clock groups gives a reference limit of '+fmt(check.threshold)+' triggers. Training and reserved inventories differ. A match cannot establish a source position.'),
        sourceStudyRows(['Calibration bank','Source','Largest difference','Time (ms)','Class','Within limit'],check.rows.map(v=>[
          names[v.pose]+' · '+v.bank,source(v.point),fmt(v.value),v.tick==null?'—':fmt(v.tick*r.sample_period_ns/1e6),
          v.category==null?'—':head[v.category],v.within?'Yes':'No'])));
    }));
  }
  for(const bank of r.banks||[]){
    box.append(sourceStudyDetails(names[bank.pose]+' · '+bank.key+' · '+bank.schedules+' paired schedules',panel=>{
      const data=bank.predictions,observed=r.views[bank.pose].patterns;
      const means=data.map((v,i)=>[source(r.points[i]),v.status.replaceAll('_',' '),...(v.mean||head.map(()=>null)).map(fmt)]);
      if(data.some(v=>v.radii)){
        const observedCount=([lo,hi])=>lo===hi?String(lo):lo+'–'+hi;
        panel.append(node('p','Cumulative trigger counts from the near endpoint through each radius. Contained means every finite solution lies in the segment. Intersecting means at least one does. Count ranges reflect missing radii. Expected counts use the same settled interval and supplied activities.'));
        data.forEach((v,i)=>{
          if(!v.radii)return;
          for(const [ray,rows] of Object.entries(v.radii)){
            panel.append(sourceStudyDetails(source(r.points[i])+' · '+ray+' ray · '+v.status,detail=>{
              detail.append(sourceStudyRows(['Radius (mm)','Contained','Expected contained','Intersecting','Expected intersecting'],
                rows.map(q=>[String(q.radius_mm),observedCount(q.contained.observed),fmt(q.contained.expected),
                  observedCount(q.intersects.observed),fmt(q.intersects.expected)])));
            }));
          }
        });
      }
      if(data.every(v=>v.record_support)){
        const percent=x=>x==null?'—':(100*x).toFixed(2)+'%';
        panel.append(node('p','A match requires all five observed counts on this view. A schedule counts once even if its Ba and mixed totals coincide. Unseen combinations can still occur. A single matching schedule cannot establish a source likelihood.'),
          sourceStudyRows(['Source','Matching schedules','Empirical mass','Mass from single schedules'],data.map((v,i)=>{
            const a=v.record_support;
            return [source(r.points[i]),a.schedules==null?'Unavailable':String(a.schedules),percent(a.empirical_mass),percent(a.one_schedule_mass)];
          })));
      }
      panel.append(sourceStudyRows(['Source','Support',...head],[['Observed','Settled',...observed],...means]),
        node('p','The record spread describes variation across modeled measurements. The calibration standard error uses paired schedule deletion. Neither is a distance error.'),
        sourceStudyRows(['Source','Spread',...head],data.flatMap((v,i)=>[
          [source(r.points[i]),'Record SD',...(v.record_sd||head.map(()=>null)).map(fmt)],
          [source(r.points[i]),'Calibration SE',...(v.calibration_se||head.map(()=>null)).map(fmt)]])));
    }));
  }
}
function showObservation(reply){
  const box=$('gegi-observation-report'),r=reply.result,p=r.point,b=r.region,t=r.background,fmt=sourceStudyNumber;
  if(reply.receipt.method==='mixed'){
    showMixedResponse(box,r);
    const a=reply.validation?.case?.activity;
    if(a){
      const error=a.errors_Bq;
      box.append(node('h5','Activity comparison after fitting'),
        node('p',(a.source_mm?'Configured Co position ('+a.source_mm.join(', ')+') mm':'Zero Co')+' · '+a.status.replaceAll('_',' ')+
          (a.truth_supported===false?' · Configured rates outside training support':'')),
        sourceStudyRows(['Source','Configured (kBq)','Fitted minus configured (kBq)'],
          [['Cs-137',fmt(a.cs_Bq/1000),error?fmt(error.cs/1000):'—'],['Co-60',fmt(a.co_Bq/1000),error?fmt(error.co/1000):'—']]),
        node('p','Errors refer to the configured hypothesis only. All alternatives were saved before the comparison.'));
    }
    if(reply.validation_error)box.append(node('p',reply.validation_error,'notice'));
    return;
  }
  if(reply.receipt.method==='stream')return showStreamObservation(box,r,reply);
  if(['prediction','spatial'].includes(reply.receipt.method))return showPrediction(box,r,reply);
  const headings={background_permitted:'No cobalt position established',undecided:'Part of the range is unresolved',
    excluded:'No compatible position on the two rays',both_sides:'Both sides remain possible',one_side:'One side remains possible'};
  const test={background_not_rejected:'Not rejected',background_rejected:'Rejected',unavailable:'Unavailable'};
  box.replaceChildren(node('h4',headings[r.decision.status]||'Position unresolved'));
  const metrics=[['Exposure per view',fmt(1000*b.seconds)+' ms'],['Known triggers · A / B− / B+',reply.receipt.observed.join(' / ')],
    ['Unresolved parents',b.observations.map(v=>v.unknown).join(' / ')]];
  if(t)metrics.push(['Barium-only test',test[t.decision]]);
  box.append(featureMetrics(metrics));
  if(b.blank){
    const blank=b.blank;
    box.append(node('h5','Independent barium background'),
      sourceStudyRows(['View','Blank exposure','Known triggers','Unresolved parents'],
        blank.counts.map((v,i)=>[['A','B−','B+'][i],blank.exposures[i],Object.values(v.marks).reduce((x,y)=>x+y,0),v.unknown])),
      node('p','The two recordings share the same expected barium contribution in each view. The interval includes counting uncertainty in the blank.','muted'));
    if(blank.projection.mean_ba_per_s)box.append(node('p','Blank alone · Mean initial Ba decays/s · '+
      blank.projection.mean_ba_per_s.map(fmt).join(' – ')));
  }
  if(r.decision.zero_co_permitted)box.append(node('p','The joint region includes zero cobalt activity.'+
    (p?' A fitted point can appear even when no cobalt is present.':'')));
  if(!t)box.append(node('p','This calibration accounts for both cobalt photons in the same decay. It reports joint distance and activity intervals using measured trigger categories.'));
  else if(t.decision!=='unavailable')box.append(node('p','The separate background test has an upper p-value of '+fmt(t.p_upper)+
    ' at the '+fmt(100*t.alpha)+'% level. A rejection alone does not identify a source or give a distance.','muted'));
  else box.append(node('p','Too few known triggers for a background comparison.','muted'));
  const method=observationMethods[reply.receipt.method||'marginal'];
  box.append(node('h5',fmt(b.confidence*100)+'% nominal outer region · '+method),
    sourceStudyRangeTable(r.profiles,[['Measured',b]]),
    node('p','These ranges allow for finite calibration, observation noise from counting statistics and unknown signals within the two modeled rays. Other directions and distances are outside this model.','muted'));
  if(p){
    box.append(node('h5','Best fit using known triggers'));
    if(!p.best.length)box.append(node('p','The fit could not distinguish the input responses.'));
    else box.append(sourceStudyRows(['Side','XYZ (mm)','Distance (mm)','Co (kBq)','Mean Ba (thousand/s)','Local SD (mm)'],
      p.best.map(x=>[x.source_mm?x.side:'No cobalt',x.source_mm?x.source_mm.map(fmt).join(', '):'—',
        x.source_mm?fmt(x.distance_mm):'—',fmt(x.co_Bq/1000),fmt(x.mean_ba_per_s/1000),
        x.local?fmt(x.local.sd_mm):x.status==='boundary'?'Boundary':'—'])));
    box.append(node('p','Local standard deviation assumes the selected side and segment. The outer region above includes alternatives.','muted'));
  }
  if(reply.validation)observationValidation(box,p,reply.validation);
  if(reply.validation_error)box.append(node('p',reply.validation_error,'notice'));
  if(reply.extensions?.length||reply.extensions_error)observationExtensions(box,reply);
  const span=(v,scale)=>v?v.map(x=>x==null?'∞':fmt(x/scale)).join(' – '):'—';
  box.append(sourceStudyDetails('Activity bounds by distance segment',panel=>{
    panel.append(node('p','Co and Ba bounds are separate projections. Their extremes need not occur together.'),
      sourceStudyRows(['Ray','Segment (mm)','Retained (mm)','Co (kBq)','Mean Ba (thousand/s)'],
        Object.entries(b.regions).flatMap(([side,rows])=>rows.map(x=>[side,span(x.segment_mm,1),
          x.distance_mm?span(x.distance_mm,1):x.status,span(x.co_Bq,1000),span(x.mean_ba_per_s,1000)]))));
  }),sourceStudyDetails('Saved analysis and input identities',panel=>{
    panel.append(node('pre',JSON.stringify({folder:'.local/gegi-observations/'+reply.receipt.id,
      observation_sha256:r.observation_sha256,calibration_sha256:r.calibration_sha256,
      region_sha256:r.region_sha256,background_sha256:r.blank_sha256??r.reference_sha256,result_sha256:reply.receipt.result_sha256},null,2)));
  }));
}
async function exportObservationPatterns(){
  const key=$('gegi-observation-list').value;
  if(observationBusy||!patternSources.has(key))return;
  observationBusy=true;observationControls();
  const status=$('gegi-observation-status');
  try{
    const url=observationRoute+'/patterns?id='+encodeURIComponent(key);
    const response=await fetch(url,{headers:{'X-Control-Token':token},cache:'no-store'});
    if(!response.ok)throw Error((await response.json()).error||'Could not export the measurement.');
    const blob=URL.createObjectURL(await response.blob()),link=node('a');
    link.href=blob;link.download='three-view-patterns.json';
    link.click();setTimeout(()=>URL.revokeObjectURL(blob),1000);
    status.textContent='Measurement export prepared. Choose Fit unknown activities or Predict at supplied activities when importing this file.';
  }catch(error){status.textContent=error.message;}
  finally{observationBusy=false;observationControls();}
}
async function observationBody(method,file){
  const mode=method==='mixed'&&patternImport?$('gegi-pattern-action').value:'';
  if(file&&file.size>2*1024*1024)throw Error('Choose a JSON file up to 2 MiB.');
  if(!mode){
    if(!file)throw Error('Choose an observation JSON file.');
    return file.text();
  }
  const input={kind:'gegi_import_patterns_v1'};
  if(mode==='fit')input.fit_activities=true;
  else{
    input.cs_equilibrium_Bq=$('gegi-pattern-cs').valueAsNumber;
    input.co_Bq=$('gegi-pattern-co').valueAsNumber;
    if(![input.cs_equilibrium_Bq,input.co_Bq].every(v=>Number.isFinite(v)&&v>=0))
      throw Error('Enter both activities in Bq. Use zero for an absent source.');
  }
  if(file)input.measurement_json=await file.text();
  else input.saved=$('gegi-observation-list').value;
  return JSON.stringify(input);
}
async function openObservation(upload){
  if(observationBusy)return;
  const info=$('gegi-observation-status');
  observationBusy=true;observationControls();
  $('gegi-observation-report').replaceChildren();
  info.textContent=upload?'Analyzing the three measured views…':'Opening the saved observation…';
  try{
    let reply;
    if(upload){
      const file=$('gegi-observation-file').files[0];
      const method=$('gegi-observation-method').value;
      const route=observationRoute+(method==='marginal'?'':'/'+method);
      const response=await fetch(route,{method:'POST',headers:{'X-Control-Token':token,'Content-Type':'application/json'},body:await observationBody(method,file)});
      reply=await response.json();
      if(!response.ok)throw Error(reply.error||'Could not analyze this observation.');
    }else reply=await api(observationRoute+'?id='+encodeURIComponent($('gegi-observation-list').value));
    showObservation(reply);
    info.textContent='Saved result · '+new Date(reply.receipt.created).toLocaleString()+' · '+reply.receipt.id.slice(0,8);
    if(upload)await observationInventory(reply.receipt.id);
  }catch(error){info.textContent=error.message;}
  finally{observationBusy=false;observationControls();}
}
function sourceStudyCascadeSupport(r){
  const panel=node('section'),fmt=sourceStudyNumber;
  panel.append(node('h5','Independent cobalt calibration at ('+r.position_mm.map(fmt).join(', ')+') mm'),
    node('p','Both cobalt lines deposited energy in '+r.two_lines+' of '+r.parents+' archived decays. The original library at this position contained '+
      r.original+' such decays out of '+r.original_parents+'. The four-position estimate still uses the original libraries.'),
    sourceStudyRows(['Cs share','Chance of at least one two-line decay in the recording','One-sided '+fmt(100*r.confidence)+'% lower bound'],
      Object.values(r.assignments).map(a=>[fmt(100*a.cs_fraction)+'%',fmt(100*a.empirical)+'%',fmt(100*a.lower)+'%'])),
    node('p','The bound uses decays that fit within the electronics tail. In the separate isolated readout, '+
      (r.isolated.triggered||0)+' triggered, '+(r.isolated.quiet||0)+' were quiet and '+(r.isolated.unknown||0)+
      ' were incomplete. Two gamma lines in one decay need not produce two triggers.'));
  return panel;
}
function sourceStudyLineValidation(r){
  const panel=node('section'),fmt=sourceStudyNumber;
  const labels={cs137_point_decay_v1:'Cesium-137',co60_point_decay_v1:'Cobalt-60'};
  const decision={unresolved_reference:'unresolved due to incomplete references',excluded:'excluded',retained:'retained'};
  panel.append(node('h4','Simulation truth after the estimate was sealed'),
    node('p','The simulated input had '+fmt(100*r.configured_fraction)+'% cesium activity and cobalt at ('+
      r.configured_mm.map(fmt).join(', ')+') mm. The sealed test left this combination '+decision[r.configured_decision]+
      '. These inputs are separate from the measured estimate.'),
    sourceStudyRows(['Source','All decays','Zero deposits','Groups after recording','Groups in recording','Decays with a line deposit','Unresolved ancestry'],
      Object.entries(r.by_source).map(([k,v])=>[labels[k],v.parents,v.zero,v.delayed_groups,v.active_groups,v.line_parents,v.unknown_ancestry].map(String))),
    node('p','The comparison covers all '+r.blocks+' simulation blocks. It counts energy deposits inside the recording, including partial energy loss. '+
      'It does not label any recorded trigger or provide another independent measurement.'));
  if(r.windows){
    const w=r.windows,keys=Object.keys(w.sources);
    panel.append(node('h5','Simulated contributions to saved waveforms'),
      node('p','All '+w.distinct_frames+' saved sample times on '+w.channels+' channels reproduced the original digital codes. '+
        'Both isotopes affected the digital codes in '+w.both_changed+' of '+w.rows.length+
        ' saved windows. The remaining '+w.unavailable.length+' triggers have no saved waveform.'),
      sourceStudyRows(['Omitted source','Windows with current','Windows with changed codes','Changed by earlier tails alone'],
        keys.map(k=>{const s=w.sources[k];return [labels[k],s.active,s.changed,s.tail_only].map(String)})),
      node('p','Each comparison keeps the same window and noise. Earlier pulses can affect the electronics after the current ends. '+
        'These changes do not identify the source of a trigger.'),
      sourceStudyDetails('Changes by saved window',section=>{
        section.append(sourceStudyRows(['Trigger ID','Omitted source','Overlapping current groups','Changed codes','Largest absolute code change'],
          w.rows.flatMap(row=>keys.map(k=>{
            const v=row.contributions[k];
            return [row.id,labels[k],v.native_groups,v.changed_codes,v.peak_codes].map(String);
          }))));
      }));
  }
  return panel;
}
function sourceStudyInventorySupport(r,lines){
  const panel=node('section'),fmt=sourceStudyNumber,rows=Object.entries(r.assignments);
  panel.append(node('h5','Separate prediction with initial barium-137m'),
    node('p','The original recording started with no daughter nuclei. This comparison assumes nuclear equilibrium before the clock starts at ('+
      r.position_mm.map(fmt).join(', ')+') mm. It uses '+r.deaths+' initial barium decays, including '+(r.deaths-r.positive)+' with zero germanium energy.'),
    sourceStudyRows(['Cs activity (kBq)','Mean line parents · empty start','Mean line parents · initial Ba only','Mean line parents · combined'],
      rows.map(([key,a])=>[fmt(a.cs_activity_Bq/1000),fmt(lines.assignments[key].cs.line.mean),fmt(a.initial_means.line),fmt(a.combined_mean)])),
    node('p','Each entry counts distinct decays with a line contribution to the crystal before readout. Several decays may overlap. '+
      'The prediction does not replace the recorded data or count accepted triggers.'),
    sourceStudyDetails('Initial inventory and current availability',section=>{
      section.append(node('p','The mean isomer lifetime is '+fmt(r.lifetime_ns/1e9)+' s. '+r.early_line+' decays in the matched library gave a line deposit within the tail duration. '+
        'The one-sided '+fmt(r.confidence*100)+'% lower bound uses only these prompt deposits. The missing-current probability concerns initial Ba alone.'),
        sourceStudyRows(['Cs activity (kBq)','Expected initial decays','Lower bound on mean line parents','Chance of an incomplete current'],
          rows.map(([,a])=>[fmt(a.cs_activity_Bq/1000),fmt(a.expected_deaths),fmt(a.initial_mean_lower),fmt(100*a.missing_current_at_least_one)+'%'])));
    }));
  return panel;
}
function sourceStudyLineSupport(r,positions){
  const panel=node('section'),pct=x=>Number((100*x).toPrecision(5))+'%';
  const rows=Object.values(r.assignments),fmt=sourceStudyNumber;
  panel.append(node('h5','Can both isotopes contribute gamma lines?'),
    node('p','The simulated source starts with no daughter nuclei. Of '+r.cs_parents+' cesium parents, '+
      r.cs_law.any.capable+' could deposit energy in germanium during '+fmt(r.live_ns/1e6)+
      ' ms if born at the start. Only '+r.cs_law.line.capable+' had a deposit traced to the 661.7 keV line.'),
    sourceStudyRows(['Cs activity share','Any Cs deposit','At least one Cs line parent','Two or more Cs line parents'],
      rows.map(a=>[pct(a.fraction),pct(a.cs.any.at_least_one),pct(a.cs.line.at_least_one),pct(a.cs.line.at_least_two)])),
    node('p','These probabilities describe the whole recording before charge collection. A partial energy deposit counts. '+
      'No observed trigger has been assigned to an isotope.'),
    sourceStudyDetails('Finite calibration and joint line support',section=>{
      section.append(node('p','A one-sided '+pct(r.confidence)+' binomial upper limit allows for finite Cs calibration. '+
        'It gives every new cesium parent the entire recording window. The cobalt cascade column counts decays with deposits from both emitted lines. '+
        'A zero in a finite library still permits a physical contribution.'),
        sourceStudyRows(['Cs share','Upper limit for one or more Cs line parents','Upper limit for two or more'],
          rows.map(a=>[pct(a.fraction),pct(a.cap_one),pct(a.cap_two)])),
        sourceStudyRows(['Cs share','Co XYZ (mm)','Both isotopes contribute lines','Paired clocks with both','Co cascade parents in library'],
          rows.flatMap(a=>Object.entries(a.positions).map(([id,v])=>[pct(a.fraction),'('+positions[id].map(fmt).join(', ')+')',
            pct(v.both_sources),v.paired_both+' / '+r.references,r.co_law[id].cascade.capable+' / '+r.co_parents[id]]))));
    }));
  return panel;
}
function sourceStudyReadoutFraction(r,sets){
  const panel=node('section'),pct=x=>Number((100*x).toPrecision(8))+'%';
  const xyz=id=>'('+r.positions_mm[id].map(sourceStudyNumber).join(', ')+')';
  const band=b=>(b.include_lower?'[':'(')+pct(b.lower)+', '+pct(b.upper)+']';
  const columns=Object.entries(r.columns);
  const retained=c=>c.bands.filter(b=>b.status==='retained').map(band).join(' or ')||'None';
  panel.append(node('h5','Cesium share of total activity on the shared readout'),
    node('p','Each cobalt position uses the same '+r.references+' reference clocks. The recorded strip mark splits the accepted cards into '+
      r.observations.join(' and ')+'. All references are complete through '+pct(r.complete_through)+' cesium.'),
    sourceStudyRows(['Co XYZ (mm)','Pure cobalt','Cs share retained in the complete range','Intervals evaluated'],
      columns.map(([id,c])=>[xyz(id),c.pure_co_rank===1?'Excluded':'Retained',retained(c),String(c.cells)])),
    node('p','Above '+pct(r.complete_through)+' at least one reference has a missing current. All positions remain unresolved there. '+
      'This boundary describes the simulation inputs. It does not estimate the isotope ratio. At 100% cesium there is no cobalt source to locate.'),
    sourceStudyDetails('Exact fraction boundaries and missing inputs',section=>{
      section.append(node('p','The lower endpoint is open except for the first interval. Each upper endpoint is included. '+
        'Fractions use the original empirical libraries and clocks. The rank test uses '+r.new+' new readouts and '+r.reused+' saved readouts.'),
        sourceStudyRows(['Co XYZ (mm)','Cs fraction of total activity','Decision'],
          columns.flatMap(([id,c])=>c.bands.map(b=>[xyz(id),(b.include_lower?'[':'(')+b.lower+', '+b.upper+']',b.status]))),
        sourceStudyRows(['Reference index','Parent ordinal','Missing above Cs fraction','Reason'],
          r.unresolved.map(m=>[String(m.index),String(m.ordinal),String(m.level),m.reason.at(-1).replaceAll('_',' ')])));
    }));
  if(r.switches?.length){
    const groups=items=>items.map(([i,g])=>i+'/'+g).join(', ')||'None';
    panel.append(sourceStudyDetails('Why the reference decision changes',section=>{
      section.append(node('p','Just above each boundary, the listed reference inputs change together. Each pair of counts gives marked and other accepted triggers. The recorded data stay fixed.'),
        sourceStudyRows(['Co XYZ (mm)','Cs share','Reference index','Co groups removed (parent ordinal/group)','Cs groups added (parent ordinal/group)','Counts at boundary','Counts just above','Rank change'],
          r.switches.flatMap(s=>s.paired.map(p=>[xyz(s.key),pct(s.fraction),String(p.index),groups(p.remove_co),groups(p.add_cs),
            p.at.join(', '),p.above.join(', '),s.rank_at+' → '+s.rank_above]))),
        node('p','Only groups arriving during the recording are shown. A change in the simulation can move the boundary without any new cesium signal.'));
    }));
  }
  if(sets){
    const range=(v,scale)=>(v.include_lower?'[':'(')+sourceStudyNumber(v.lower*scale)+', '+sourceStudyNumber(v.upper*scale)+(v.include_upper?']':')');
    const pair=(name,p)=>[name,p.status==='retained'?'Retained':'Unresolved',range(p.cs_fraction,100),range(p.cs_Bq,.001),range(p.co_Bq,.001)];
    const kept=Object.entries(sets.columns).flatMap(([id,cells])=>cells.filter(p=>p.status==='retained').map(p=>pair(xyz(id),p)));
    panel.append(node('h5','Coupled activities on the original clock'),
      node('p','Both activities must add to the same total. Read the two columns together. Each row also requires the indicated cesium share. The '+sourceStudyNumber(100*sets.timing_confidence)+'% timing interval applies only to the sum.'),
      sourceStudyRows(['Co XYZ (mm)','Fraction test','Cs share (%)','Cs-137 (kBq)','Co-60 (kBq)'],[
        ...kept,pair('All candidate positions',sets.unresolved),pair('No cobalt',sets.pure_cs)]),
      node('p','Round brackets exclude an endpoint. Square brackets include it. Missing currents leave the unresolved rows open. They cannot establish a source activity or exclude a position.'));
  }
  return panel;
}
function sourceStudySingleOutcome(data){
  const panel=node('section'),fmt=sourceStudyNumber,clock=data.total_activity;
  const rate=x=>fmt(x/1000),xyz=v=>'('+v.map(fmt).join(', ')+')';
  const positions=keys=>keys.map(k=>xyz(data.positions_mm[k])).join(' or ')||'None';
  panel.append(node('h4','Single-view result · position unavailable'),
    featureMetrics([['All trigger cards',data.trigger_ids.length],['Candidates',data.candidate_ids.length],
      ['Without energy',data.without_energy_ids.length],['Total activity',rate(clock.mle_Bq)+' kBq']]),
    node('p','The '+fmt(clock.confidence*100)+'% timing interval for total activity is '+
      clock.interval_Bq.map(rate).join(' – ')+' kBq. It uses '+clock.parent_count+' simulated parent decays and the last birth at '+
      fmt(clock.last_birth_s*1000)+' ms. The recorded trigger count alone cannot provide this estimate.'),
    node('p','Neither source has a resolved position, distance, uncertainty interval or individual activity. The isolated and continuous models support different choices.'),
    ...(data.readout_fraction?[sourceStudyReadoutFraction(data.readout_fraction,data.activity_sets)]:[]),
    ...(data.line_support?[sourceStudyLineSupport(data.line_support,data.positions_mm)]:[]),
    ...(data.inventory_support?[sourceStudyInventorySupport(data.inventory_support,data.line_support)]:[]),
    ...(data.cascade_support?[sourceStudyCascadeSupport(data.cascade_support)]:[]),
    node('h5','Competing cobalt positions'),
    sourceStudyRows(['Evidence','Preferred XYZ (mm)'],[
      ['Isolated counts · fixed response',positions(data.isolated.maximizers)],
      ...Object.values(data.spectral).map(a=>['Continuous spectrum · Cs / Co '+a.rates_Bq.map(rate).join(' / ')+' kBq',positions(a.closest)])
    ]),
    node('p','Accounting for finite calibration retains '+data.finite_positions.length+' of '+
      Object.keys(data.positions_mm).length+' positions. The isolated model missed the distance in '+
      data.holdout.filter(x=>x.radius==='wrong_for_all').length+' of '+data.holdout.length+
      ' independent comparisons. Scores from these different models cannot be combined.'),
    sourceStudyDetails('Count model and independent comparisons',section=>{
      section.append(node('p',data.isolated.completions+' possible completions cover '+data.isolated.missing+
        ' unresolved reference signals. The relative likelihoods below assume fixed empirical responses.'),
        sourceStudyRows(['Co XYZ (mm)','Relative likelihood','Retained with finite calibration'],
          Object.entries(data.isolated.profiles).map(([id,m])=>[positions([id]),m.relative_likelihood.map(fmt).join(' – '),
            data.finite_positions.includes(id)?'Yes':'No'])),
        sourceStudyRows(['Independent case','Configured XYZ (mm)','Preferred XYZ (mm)','Distance decision'],
          data.holdout.map(h=>[h.case_id,positions([h.configured]),positions(h.maximizers),h.radius.replaceAll('_',' ')])));
    }),
    sourceStudyDetails('Conditional signals and geometry',section=>{
      const c=data.conditional,g=data.geometry;
      section.append(node('p','For original IDs '+c.ids.join(', ')+', the two separate signal hypotheses have unresolved parent responses and too few effective samples to rank them.'),
        sourceStudyRows(['Conditional XYZ (mm)','Numerator effective samples','Selection effective samples','Unresolved parents'],
          c.attempts.map(a=>[xyz(a.source_mm),fmt(a.numerator_ess),fmt(a.selection_ess),a.unknown_native_parents.join(', ')])),
        node('p','For original IDs '+g.ids.join(', ')+', geometric compatibility retains parallel incidence. The best grouped residuals are '+
          g.ids.map(id=>fmt(g.min_group_rms[id])).join(' and ')+' in nominal noise units. These paths do not measure distance.'),
        sourceStudyRows(['Ray direction','Compatible tested bands (mm)','Parallel incidence'],
          g.rays.map(r=>[xyz(r.unit),r.common_mm.map(v=>v.map(fmt).join(' – ')).join(' or ')||'None',r.parallel?'Compatible':'Excluded'])));
    }),
    sourceStudyDetails('Original trigger IDs',section=>{
      section.append(node('p','Candidates include signals with missing energy. Every original card stays in the analysis.'),
        sourceStudyRows(['Selection','Original IDs'],[['All',data.trigger_ids.join(', ')],['Candidates',data.candidate_ids.join(', ')],
          ['Without energy',data.without_energy_ids.join(', ')]]));
    }));
  return panel;
}
function sourceStudyMixedActivity(data){
  const panel=node('section'),fmt=sourceStudyNumber,obs=data.observed,clock=data.clock;
  const position=id=>'('+data.positions_mm[id].map(fmt).join(', ')+')';
  const positions=keys=>keys.map(position).join(' or ')||'No retained point';
  const rates=key=>data.activities_Bq[key].map(x=>fmt(x/1000)).join(' / ');
  const rank=r=>r.upper_rank+' / '+r.denominator;
  const available=data.independent.filter(r=>r.status==='available');
  if(data.continuous_spectra){
    const study=data.continuous_spectra,select=node('select'),plot=node('div');
    const rows=[{name:'Original single view',summary:study.original}];
    const scores=[];
    if(data.clock_spectra){
      const clock=data.clock_spectra;
      for(const a of Object.values(clock.assignments)){
        const label=a.rates_Bq.map(x=>fmt(x/1000)).join(' / ');
        for(const [key,r] of Object.entries(a.records)){
          rows.push({name:'Single-view template · '+label+' kBq · '+position(key)+' mm'+(r.gap==null?' · open prefix':''),summary:r.summary});
          scores.push([label,position(key),r.summary.triggers,r.summary.without_energy,
            r.gap==null?'Open':fmt(r.gap/clock.divisor),a.closest==null?'Unavailable':a.closest.includes(key)?'Yes':'']);
        }
      }
    }
    for(const r of study.cases)r.views.forEach((id,j)=>{
      const view=study.views[id];
      rows.push({name:position(r.example)+' mm · '+['A','B−','B+'][j]+(view.status==='open'?' · open prefix':''),
        summary:view.summary});
    });
    rows.forEach((row,i)=>{const opt=node('option',row.name);opt.value=String(i);select.append(opt);});
    select.setAttribute('aria-label','Measured spectrum by exposure');
    const show=()=>{
      const {name,summary:s}=rows[Number(select.value)];
      plot.replaceChildren(dualSpectrum(s.histogram,s.triggers,{title:name,denominatorUnit:'accepted triggers'}),
        node('p',s.triggers+' accepted triggers include '+s.without_energy+' without energy and '+s.guard+
          ' with guard collection. The comparison keeps missing energies in a separate category.','muted'));
    };
    select.addEventListener('change',show);
    show();
    panel.append(node('h4','Measured energy spectra'),select,plot);
    if(data.line_topologies){
      const ls=data.line_topologies;
      panel.append(node('h4','Single view · measured strip pairings'),
        node('p','The original diagnostic windows are '+ls.windows.map(w=>w.window_keV.join('–')).join(', ')+
          ' keV. Of '+ls.total+' accepted triggers, '+ls.missing+' have no assigned energy.'),
        sourceStudyRows(['ID','Energy (keV)','X / Y strips','Site model','Pairings','Unresolved','Smallest worst pair gap (keV)'],
          ls.rows.map(r=>[r.id,r.energy_keV.toFixed(3),r.x_strips.length+' / '+r.y_strips.length,
            r.topology?.site_count??'Summary only',r.topology?.pairs.length??'—',r.topology?.unresolved??'—',
            r.topology?.minimum_maximum_difference_keV.toFixed(3)??'—'])),
        node('p','The gap is the largest absolute X–Y energy difference in a pairing, minimized over all pairings. It does not select a pairing or prove full absorption. Strip sharing and interaction order remain unresolved.','muted'));
    }
    if(data.ordered_line_geometry){
      const g=data.ordered_line_geometry;
      panel.append(node('h4','Single view · Compton geometry at strip centers'),
        sourceStudyRows(['ID','Paths','Allowed angles','Outside model','Unknown paths','Orders without states','Best internal gap (°)'],
          g.events.map(e=>[e.id,e.known_paths,e.admissible,e.unsupported,e.unresolved_paths,e.missing_orders,
            e.internal_minimum?.gap_deg.toFixed(3)??'—'])),
        sourceStudyRows(['Source (mm)','Finite gap (°)','Parallel gap (°)'],
          Object.entries(g.common).map(([key,v])=>[g.positions_mm[key].join(', '),
            v.max_abs_deg.toFixed(3),v.parallel_max_abs_deg.toFixed(3)])),
        node('p','Each path uses measured strip averages and full absorption. Each event minimizes its largest scatter angle discrepancy. The table shows the worst event at each position. Energy disagreement between faces can remain large even at a small angular gap. These gaps carry no calibrated probability.','muted'));
    }
    if(data.strip_footprint){
      const g=data.strip_footprint;
      const group=p=>'X'+p.x.join('+')+' / Y'+p.y.join('+');
      const name=v=>(v.parallel?'Parallel toward ':'')+'('+v.source_mm.join(', ')+')';
      const counts=r=>r.flagged_interior+' / '+r.flagged_tried;
      panel.append(node('h4','Single view · paths inside strip groups'),
        node('p','Each face may split one signal across adjacent strips. The energy check uses the larger of '+
          g.pair_absolute_keV+' keV and '+(g.pair_relative*100)+'% of the larger group total. All assignments remain in the calculation.'),
        sourceStudyRows(['ID','Assignments','Orders','Outside model','Groups passing the energy check','Peak gap (keV)'],
          g.events.map(e=>[e.id,e.assignments,e.orders,e.unsupported,
            e.matches.map(m=>m.pairs.map(group).join(' · ')).join(' | ')||'—',
            e.matches.map(m=>m.maximum_gap_keV.toFixed(3)).join(' | ')||'—'])),
        sourceStudyRows(['Source (mm)',...g.events.map(e=>'ID '+e.id+' paths'),'All events'],
          Object.entries(g.views).map(([k,v])=>[name(v),...g.events.map(e=>counts(e.views[k])),
            g.common[k]?'Path found':'Undecided'])),
        node('p','Counts show interior paths found / supported orders tried for groups passing the energy check. A path uses one effective location per group and full absorption. Missing paths remain undecided. Counts do not measure probabilities or resolve charge sharing.','muted'));
    }
    if(data.strip_ray_bands){
      const g=data.strip_ray_bands;
      const intervals=rows=>rows.map(b=>'('+b.map(x=>x.toFixed(2)).join(', ')+')').join(' ∪ ')||'Undecided';
      panel.append(node('h4','Single view · continuous radial solutions'),
        sourceStudyRows(['Unit direction','All assignments (mm)','Energy check passed (mm)','Parallel with energy check'],
          g.rays.map(r=>[r.unit.map(x=>x.toFixed(3)).join(', '),intervals(r.all_paths.common_mm),
            intervals(r.group_rule.common_mm),r.group_rule.parallel?'Path found':'Undecided'])),
        node('p','Each interval contains paths for all events. The calculation rotates '+g.families+
          ' saved paths about their first interaction, preserving scatter angles and flight lengths. Open intervals span at most the nearest input to the simulation boundary. Their endpoints do not measure distance uncertainty. Uncovered distances remain undecided.','muted'));
    }
    if(data.strip_pulses){
      const g=data.strip_pulses;
      const view=v=>(v.parallel?'Parallel toward ':'')+'('+v.source_mm.join(', ')+')';
      const num=x=>x?.toFixed(2)??'—';
      panel.append(node('h4','Single view · measured waveform comparison'),
        node('p',g.qualified+' native positions available, '+g.unknown+' unknown. Each path uses one effective charge point per group. The first interaction time varies over '+g.onset_ns.join(' to ')+' ns relative to the trigger.'),
        sourceStudyRows(['ID','Source (mm)','Order','Onset (ns)','Grouped RMS','Full RMS','Status'],
          g.paths.map(r=>[r.id,view(g.views[r.view]),r.order.join(' → '),num(r.first_onset_ns),
            num(r.group_rms),num(r.full_rms),r.status])),
        node('p','Root mean square differences use the nominal noise scale. Group sums are divided by the square root of their channel count. The full result keeps every channel at the same time offset. The point model omits split-charge transport. Only the saved positions are compared.','muted'));
    }
    if(data.three_view_strip_patterns){
      const g=data.three_view_strip_patterns;
      const label=k=>'('+g.positions_mm[k].join(', ')+')';
      panel.append(node('h4','Three views · simultaneous electrode signals'),
        sourceStudyRows(['Simulated (mm)','Closest (mm)','Position error (mm)','Signed range error (mm)','Outcome'],
          g.cases.map(c=>[label(c.example),c.closest.map(label).join(' | ')||'—',
            c.errors.map(e=>e.position_mm.toFixed(2)).join(' | ')||'—',
            c.errors.map(e=>e.range_mm.toFixed(2)).join(' | ')||'—',c.outcome])),
        node('p','Each trigger retains its active electrodes on both faces and guards. The comparison needs a nonempty record on each side of every paired exposure. Empty records remain unavailable. These cases reuse the same calibration templates.','muted'));
    }
    if(scores.length)panel.append(node('h4','Single view · source activity and distance'),
      sourceStudyRows(['Cs / Co (kBq)','Co-60 (mm)','Triggers','No energy','Mean gap','Closest in group'],scores),
      node('p','Each template uses the original parent count and last arrival time. Smaller gaps indicate closer cumulative spectra. One paired simulation per hypothesis cannot establish a confidence interval.','muted'));
    panel.append(node('h4','Three views · closest continuous spectra'),
      sourceStudyRows(['Simulated Co-60 (mm)','Closest mean spectrum (mm)','Distance (mm)','Choices by background recording (mm)'],
        study.cases.map(r=>[position(r.example),positions(r.closest),r.distances_mm.map(fmt).join(' or '),positions(r.donor_choices)])),
      node('p','Each background comparison uses the common recorded duration for all positions. The closest mean uses the other three cases. Their spread is descriptive. The original single view has a different starting inventory and clock.','muted'));
  }
  if(data.count_holdout){
    const decision=s=>({wrong_for_all:'Wrong',correct_for_all:'Correct',ambiguous:'Ambiguous'})[s];
    panel.append(node('h4','Single-view mixed sources · independent cases'),
      node('p','These isolated readings use all four independent simulations. Each row compares the fitted maximum with the configured source after inference.'),
      sourceStudyRows(['Configured XYZ (mm)','Triggers / marked','Unknown','Maximum (mm)','Side','Distance'],
        data.count_holdout.cases.map(r=>[position(r.configured),r.triggered+' / '+r.marked,r.unknown.length,
          positions(r.maximizers),decision(r.side),decision(r.radius)])),
      node('p','Correct or wrong means the result holds for every completion of missing signals. Independent cases have separate simulated decays. The continuous readout retains its own missing records.','muted'));
  }
  if(data.count_stop){
    const s=data.count_stop;
    const range=([lo,hi],scale=1)=>fmt(lo*scale)+(lo===hi?'':' – '+fmt(hi*scale));
    panel.append(node('h4','Original single view · Cs-137 and Co-60'),
      node('p','The recording stopped at '+s.clock.parent_count+' decays. The fixed response model fits the isotope split at each cobalt position using all '+(s.observed_counts[0]+s.observed_counts[1])+' accepted cards.'),
      sourceStudyRows(['Cobalt XYZ (mm)','Co-60 share (%)','Co-60 (kBq)','Cs-137 (kBq)','Relative likelihood'],
        Object.entries(s.summary).map(([k,p])=>[position(k),range(p.co_fraction,100),range(p.co_Bq,.001),
          range(p.cs_Bq,.001),range(p.relative_likelihood)])),
      node('p','The fixed-bank maximum occurs at '+positions(s.maximizers)+' mm. With calibration uncertainty the allowed set is '+positions(s.finite_positions)+' mm.'),
      node('p','Ranges span '+s.completions+' outcomes for missing currents. They are not confidence intervals. The isolated model can select the wrong distance.','muted'));
  }
  if(data.marked_profile){
    const s=data.marked_profile;
    const range=([lo,hi],div=1)=>fmt(lo/div)+(lo===hi?'':' – '+(hi==null?'unbounded':fmt(hi/div)));
    panel.append(node('h4','Estimated Co-60 position and activity'),
      node('p','The isolated model combines three views using the number of triggered parents and the X1–8 strip mark. It estimates one source activity across the views.'),
      sourceStudyRows(['Simulated source (mm)','Maximum likelihood (mm)','Activity at maximum (kBq)','Activity envelope (kBq)'],
        s.cases.map(r=>[position(r.example),positions(r.maximizers),
          r.maximizers.map(k=>range(r.by_position[k].activity_Bq,1000)).join(' or '),range(r.activity_envelope_Bq,1000)])),
      node('p','The '+fmt(100*s.confidence)+'% activity envelope includes all positions and unknown completions. A maximum can select the wrong side. Relative likelihood is not a source probability.','muted'),
      sourceStudyDetails('All candidate positions and relative likelihoods',box=>{
        box.append(sourceStudyRows(['Simulated source (mm)','Candidate (mm)','Relative likelihood','Activity (kBq)','Interval (kBq)'],
          s.cases.flatMap(r=>Object.entries(r.by_position).map(([key,p])=>[position(r.example),position(key),
            range(p.relative_likelihood),range(p.activity_Bq,1000),range(p.activity_interval_Bq,1000)]))));
      }));
  }
  if(data.inventory_location){
    const study=data.inventory_location;
    const interval=values=>values.map(x=>x==null?'unbounded':fmt(x/1000)).join(' to ');
    panel.append(node('h4','Isolated mixed sources · position and rates'),
      node('p','Each case uses the other cases to calibrate the initial Ba-137m response. The likelihood uses mixed counts. Its maxima can change with unresolved signals.'),
      sourceStudyRows(['Simulated Co-60 (mm)','Possible maxima (mm)','Retained distances (mm)','Completions','No supported fit'],
        study.cases.map(r=>[position(r.example),positions(r.maximizers),r.distances_mm.map(fmt).join(' or ')||'None',r.completions,r.unavailable])),
      node('p',fmt(100*study.confidence)+'% conservative bounds per case include finite calibration uncertainty. The rates below are projections for each retained position under the isolated model.'),
      sourceStudyRows(['Simulated Co-60 (mm)','Possible Co-60 (mm)','Co-60 (kBq)','Mean initial Ba-137m (thousand decays/s)','Equivalent Cs-137 (kBq)'],
        study.cases.flatMap(r=>r.retained.map(id=>[position(r.example),position(id),interval(r.outer[id].cobalt_Bq),
          interval(r.outer[id].initial_barium_mean_rate_per_s),interval(r.outer[id].equilibrium_cs_Bq)]))),
      node('p','The Cs-137 column converts the mean initial Ba rate assuming secular equilibrium and no current from new cesium families. Cases share calibration signals. These bounds do not apply to the continuous records below.','muted'));
  }
  if(data.single_parent_matrix){
    const g=data.single_parent_matrix;
    const xyz={...g.positions_mm,...g.local_positions_mm};
    const window=g.line.window_keV;
    panel.append(node('h4','Isolated decays · measured response matrix'),
      node('p','Each Co-60 parent contributes once. A trigger with guard collection is counted first. The remaining triggers are classified by the measured energy and the '+window.join('–')+' keV window.'),
      sourceStudyRows(['Local source (mm)','Parents','Quiet','Guard','No energy','Below','In window','Above','Unknown','Trigger probability (%)'],
        Object.entries(g.summary).map(([k,r])=>[xyz[k].join(', '),r.n,r.quiet,r.guard,r.missing,r.below,r.line,r.above,r.unknown,
          g.limits[k].trigger.map(x=>(100*x).toFixed(2)).join('–')])),
      node('p',fmt(100*g.confidence)+'% simultaneous calibration limits per case include unknown outcomes. A zero observed count can still have positive probability.'),
      sourceStudyRows(['Case','Two independent rate columns','Independent position pairs'],
        g.cases.map(r=>[r.case_id,Object.values(r.rate_ranks).filter(n=>n===2).length+' / '+Object.keys(r.rate_ranks).length,
          r.pair_ranks.filter(p=>p.rank===3).length+' / '+r.pair_ranks.length])),
      node('p','Rank uses the known empirical joint contact and energy frequencies across three poses. Finite calibration and detector response uncertainty can still leave several source positions possible.','muted'));
  }
  if(data.parent_response_sets){
    const g=data.parent_response_sets;
    const interval=a=>a?a.map(x=>x==null?'unbounded':fmt(x/1000)).join(' to '):'Undecided';
    panel.append(node('h4','Joint position and rate bounds from measured trigger classes'),
      node('p',g.overlap+' of '+g.pairs+' position pairs admit identical categorical efficiencies inside the calibration bounds at equal source strength.'),
      sourceStudyRows(['Simulated source (mm)','Retained radii (mm)','Retained positions','Solver unknowns','Contains source'],
        g.cases.map(c=>[position(c.example),c.distances_mm.map(fmt).join(' or ')||'None',c.retained.length,
          c.undecided.length,c.contains_reference?'Yes':'No'])),
      sourceStudyRows(['Case','Possible source (mm)','Co-60 (kBq)','Initial Ba-137m (thousand decays/s)'],
        g.cases.flatMap(c=>c.retained.map(k=>[c.case_id,position(k),interval(c.fits[k].cobalt_Bq),
          interval(c.fits[k].initial_barium_mean_rate_per_s)]))),
      node('p',fmt(100*g.confidence)+'% outer sets apply separately to each isolated case on this grid. Each rate interval is a projection. The endpoints need not hold jointly. Continuous pileup is outside this model.','muted'));
  }
  if(data.parent_mark_likelihood){
    const rows=data.parent_mark_likelihood.cases;
    panel.append(node('h4','Isolated known triggers · joint response fit'),
      node('p','The fit estimates two rates and the measured pattern probabilities together. Unseen means neither calibration sample contains the observed pattern at that pose.'),
      sourceStudyRows(['Simulated source (mm)','Highest iterate (mm)','Position error (mm)','Known triggers','Unresolved','Unseen at highest'],
        rows.map(c=>[position(c.example),positions(c.highest)||'Unavailable',c.errors.map(e=>fmt(e.position_mm)).join(' / ')||'—',
          c.known_triggers,c.unresolved_by_view.reduce((a,b)=>a+b,0),c.highest.map(k=>c.fits[k].unseen_triggers).join(' / ')||'—'])),
      sourceStudyRows(['Case','Candidate (mm)','Co-60 (Bq)','Initial Ba-137m (/s)','Relative log likelihood','Updates','Stop'],
        rows.flatMap(c=>Object.entries(c.fits).map(([k,f])=>[c.case_id,position(k),f.cobalt_Bq?.toPrecision(4)??'—',
          f.initial_barium_mean_rate_per_s?.toPrecision(4)??'—',f.log_relative?.toFixed(3)??'—',f.updates??'—',f.status]))),
      node('p','Each value is relative to saturated calibration and observed counts. A small update can occur at a poor fit. The bounds above retain the remaining unknowns.','muted'));
  }
  if(data.archive_cobalt_marks){
    const g=data.archive_cobalt_marks;
    panel.append(node('h4','Independent Co-60 response at '+position(g.position)+' mm'),
      node('p',g.n+' parents produced '+g.summary.trigger+' known triggers, '+g.quiet+' quiet outcomes and '+g.unknown+
        ' unknown outcomes. The simultaneous trigger probability bounds are '+g.limits.trigger.map(x=>(100*x).toFixed(3)).join('–')+'%.'),
      sourceStudyRows(['Original pilot split','Parents','Known triggers','Unseen in archive'],
        Object.entries(g.comparison).map(([k,r])=>[k,r.n,r.known_triggers,Object.values(r.unseen).reduce((a,b)=>a+b,0)])),
      node('p','The independent archive represents only this local source position. Other detector poses retain their original calibration.','muted'));
  }
  if(data.first_interaction_map){
    const g=data.first_interaction_map,source=node('select'),line=node('select'),view=node('div');
    const pct=x=>(100*x).toFixed(4)+'%',local=k=>'('+g.positions_mm[k].join(', ')+')';
    const energies=g.rows[g.comparison[0].key].map(r=>r.energy_keV);
    for(const key of Object.keys(g.rows))source.add(new Option(local(key)+' mm',key));
    for(const energy of energies)line.add(new Option(energy+' keV',String(energy)));
    source.value=g.comparison[0].key;line.value='662';
    source.setAttribute('aria-label','Source in detector coordinates');
    line.setAttribute('aria-label','Photon energy');
    function showMap(){
      const energy=Number(line.value),r=g.rows[source.value].find(row=>row.energy_keV===energy);
      const edges=g.grid.xy_edges_mm,peak=Math.max(...r.cells.flat());
      const plot=node('canvas'),cx=plot.getContext('2d');
      plot.width=560;plot.height=496;plot.style.width='min(100%, 350px)';
      plot.setAttribute('role','img');
      plot.setAttribute('aria-label','Direct first interaction probability by crystal region for '+local(source.value)+' mm, '+energy+' keV');
      cx.fillStyle='#f5f8fb';cx.fillRect(0,0,560,496);
      r.cells.forEach((column,i)=>column.forEach((p,j)=>{
        if(p===0)return;
        cx.fillStyle='hsl(197 74% '+(96-67*p/peak)+'%)';
        cx.fillRect(275+4.5*edges[i],222-4.5*edges[j+1],4.5*(edges[i+1]-edges[i])-.6,4.5*(edges[j+1]-edges[j])-.6);
      }));
      cx.fillStyle='#15334a';cx.font='18px sans-serif';cx.textAlign='center';
      for(const tick of [-45,0,45]){
        cx.fillText(tick,275+4.5*tick,450);cx.fillText(tick,49,228-4.5*tick);
      }
      cx.fillText('X (mm)',275,482);cx.fillText('Y (mm)',42,184);
      view.replaceChildren(plot,node('p','Darker cells have higher probability per emitted photon. The darkest cell is '+
        pct(peak)+'. Each region includes the full crystal depth. The outer bins include the periphery.','muted'),
        sourceStudyRows(['Local XYZ (mm)','Any first interaction','Photoelectric','Compton','Rayleigh + pair'],
          [[local(source.value),pct(r.total),pct(r.photoelectric),pct(r.compton),pct(r.rayleigh_and_pair)]]),
        node('p','For equal exposures at the three poses, the predicted shares below cancel the common emission rate for this one photon energy.'),
        sourceStudyRows(['World XYZ (mm)','A','B−','B+'],g.profiles.filter(p=>p.energy_keV===energy)
          .map(p=>[position(p.key),...p.equal_exposure_fraction.map(pct)])));
    }
    source.onchange=line.onchange=showMap;
    panel.append(node('h4','Direct photons · first interaction in germanium'),
      node('p','Choose a local source and energy to see where an unscattered photon first interacts. This model stops before charge collection and triggering.'),
      source,line,view,node('h4','Independent 662 keV transport'),
      sourceStudyRows(['Local XYZ (mm)','Direct model','Any deposit','Fraction ± sampling error'],
        g.comparison.map(c=>[local(c.key),pct(c.direct),c.nonzero+' / '+c.emitted,pct(c.fraction)+' ± '+pct(c.binomial_se)])),
      node('p','Full transport counts all photons with a positive Ge deposit, including secondary paths. The two columns measure different outcomes. Only the transport fraction carries a binomial standard error.','muted'));
    showMap();
  }
  if(data.photon_strip_contrast){
    const g=data.photon_strip_contrast;
    panel.append(node('h4','Which side did the 662 keV photons come from?'),
      node('p','The two direct maps set a fixed weight for each X strip. Each accepted reading contributes the mean weight of its collecting X contacts. Negative totals indicate left, positive totals indicate right.'),
      sourceStudyRows(['Configured XYZ (mm)','Accepted','Rejected','Unknown','Score per 1,000 photons','Side','Correct batches','Unresolved'],
        g.summary.map(r=>[position(r.key),r.accepted,r.rejected,r.missing,r.completion.map(x=>(1000*x).toFixed(2)).join(' to '),
          r.decision,r.correct+' / '+r.batches,r.unresolved])),
      node('p','Each range allows every missing signal its full score range. It excludes sampling error. Both sources have the same radius. These archived electronics differ from the current decay readout.','muted'));
  }
  if(data.line_pose_projection){
    const g=data.line_pose_projection;
    panel.append(node('h4','Exploratory range from three detector positions'),
      node('p','Counts at or above 663 keV are shown in A / B− / B+ order. The fit allows both Co-60 lines and possible leakage from the fixed Ba-137m source. It assumes each line has the same acceptance factor at all poses.'),
      sourceStudyRows(['Simulated XYZ (mm)','Above','Unknown','Highest likelihood (mm)','Position error (mm)','Retained XYZ (mm)','Range (mm)'],
        g.cases.map(c=>[position(c.example),c.above.join(' / '),c.unknown.join(' / '),positions(c.highest),
          c.errors_mm.map(fmt).join(' / '),positions(c.retained),c.distances_mm.map(fmt).join(' or ')||'No retained point'])),
      node('p','Each row combines all possible counts from unresolved parents. The '+fmt(100*g.confidence)+
        '% per-case construction uses simultaneous binomial intervals under the projected model. The whole-parent bounds still apply. Coverage on new sources remains unmeasured.','muted'));
  }
  if(data.pose_leakage_bound){
    const g=data.pose_leakage_bound;
    panel.append(node('h4','Three poses with independent Ba-137m measurements'),
      node('p','Separate barium observations limit leakage into the high-energy class. The model also counts all observed triggers outside that class, including readings without an energy.'),
      sourceStudyRows(['Configured XYZ (mm)','Retained XYZ (mm)','Range (mm)','Possible Ba share by retained point'],
        g.cases.map(c=>[position(c.example),positions(c.retained),c.distances_mm.map(fmt).join(' or ')||'—',
          c.retained.map(k=>c.ba_share[k].map(v=>(100*v).toFixed(1)+'%').join(' to ')).join(' / ')||'—'])),
      node('p','The percentages apply only to above-window triggers. The bound assumes the same barium response at each corresponding pose in calibration and observation.','muted'));
  }
  if(data.cobalt_incidence){
    const g=data.cobalt_incidence,s=g.summary;
    panel.append(node('h4','Co-60 emission geometry at ('+g.source_mm.join(', ')+') mm'),
      node('p',s.parents+' complete decays emitted '+s.photons+' source photons. '+s.both_windows_once+
        ' decays emitted exactly one photon in each diagnostic window. Secondary photons are excluded from the emission count.'),
      sourceStudyRows(['Photon energy (keV)','Emitted photons'],
        [...g.lines.map((r,i)=>[r.window_keV.join('–'),i?s.second_window:s.first_window]),['Other energies',s.other]]),
      sourceStudyRows(['Straight rays crossing Ge per decay','Decays','Share'],
        [['None',s.ray_misses],['One',s.one_crossing],['Two or more',s.multiple_crossings]]
          .map(([name,n])=>[name,n,(100*n/s.parents).toFixed(3)+'%'])),
      node('p','These rays follow the emission directions through the crystal geometry. Material interactions can change their paths. A crossing alone does not predict a measured trigger.','muted'));
  }
  if(data.cobalt_contact_response){
    const g=data.cobalt_contact_response,s=g.contributions,select=node('select'),table=node('div');
    const range=values=>values.map(x=>(100*x).toFixed(3)+'%').join(' to ');
    select.add(new Option('Any first trigger',''));
    for(let i=1;i<=34;i++)select.add(new Option('Contact '+i,String(i)));
    select.setAttribute('aria-label','Trigger or electrode response');
    function showContact(){
      table.replaceChildren(sourceStudyRows(['Straight rays crossing Ge','Decays','Known triggers','Quiet','Unknown','Selected response'],
        Object.entries(g.crossings).map(([k,c])=>[k==='2'?'2 or more':k,c.n,c.triggered,c.quiet,c.unknown,
          range(select.value?c.contact_bounds[Number(select.value)-1]:c.trigger_bounds)])));
    }
    select.onchange=showContact;
    panel.append(node('h4','Measured contacts by emission geometry'),
      node('p',s.positive+' decays deposited energy in the crystal. '+s.multiple_source_photons+
        ' had contributions from multiple source photons. '+s.no_crossing+' deposited energy despite all original straight rays missing the crystal.'),
      select,table,node('p','Each decay contributes once. Contacts can occur together on the first trigger. The ranges cover missing responses at this one simulated position and exclude sampling error.','muted'));
    showContact();
  }
  if(data.pose_range_response){
    const g=data.pose_range_response,slider=node('input'),label=node('output'),table=node('div');
    const nodes=g.profiles.left,low=nodes[0].distance_mm,high=nodes.at(-1).distance_mm;
    slider.type='range';slider.min=0;slider.max=nodes.length-1;slider.step='any';
    slider.value=(nodes.length-1)/2;
    slider.setAttribute('aria-label','Distance from pose A in millimetres');
    function showRange(){
      const index=Number(slider.value),i=Math.min(Math.floor(index),nodes.length-2),u=index-i;
      const distance=low+(high-low)*index/(nodes.length-1);
      label.textContent=distance.toFixed(2)+' mm from A';
      slider.setAttribute('aria-valuetext',label.textContent);
      table.replaceChildren(sourceStudyRows(['Ray','XYZ (mm)','A share','B− share','B+ share'],
        Object.entries(g.profiles).map(([key,rows])=>{
          const blend=field=>rows[i][field].map((p,j)=>(1-u)*p+u*rows[i+1][field][j]);
          const p=blend('offsets'),total=p.reduce((a,b)=>a+b,0);
          return [key,blend('source_mm').map(x=>x.toFixed(1)).join(', '),...p.map(x=>(100*x/total).toFixed(2)+'%')];
        })));
    }
    panel.append(node('h4','Direct interaction shares versus distance'),slider,label,table,
      node('p','Equal exposure at each detector pose. The two diagonal rays use the original whole-decay endpoints and an interpolated two-line response between them. These fractions precede trigger selection.','muted'));
    slider.oninput=showRange;
    showRange();
  }
  if(data.pose_range_information){
    const g=data.pose_range_information,side=node('select'),repeats=node('input'),table=node('div');
    side.add(new Option('Left ray','left'));side.add(new Option('Right ray','right'));
    side.setAttribute('aria-label','Source ray');
    repeats.type='number';repeats.min='1';repeats.step='1';repeats.value='1';
    repeats.setAttribute('aria-label','Number of independent exposures per pose');
    const span=values=>Math.min(...values).toFixed(2)+'–'+Math.max(...values).toFixed(2);
    function showInformation(){
      const n=Number(repeats.value);
      if(!Number.isSafeInteger(n)||n<=0){
        table.replaceChildren(node('p','Enter a positive whole number of exposures.'));
        return;
      }
      table.replaceChildren(node('p','Total time per pose '+fmt(n*g.seconds*1000)+' ms with the original background calibration.'),
        sourceStudyRows(['Distance (mm)','Local SD lower bound (mm)','Limit at fixed calibration (mm)','Equal variance contributions (exposures)','Other exact matches'],
          g.results.filter(r=>r.side===side.value).map(r=>{
            const rows=r.completions,summary=r.summary;
            if(!summary.sd_bound_mm)return [fmt(r.distance_mm),'Unidentified','—','—','—'];
            return [r.distance_mm.toFixed(2),
              span(rows.map(v=>Math.sqrt(v.count_variance_mm2/n+v.calibration_variance_mm2))),
              span(summary.calibration_limit_mm),summary.equal_contribution_exposures?span(summary.equal_contribution_exposures):'—',
              r.unresolved_cases?'Undecided':r.alternative_cases+' / '+rows.length+' cases'];
          })));
    }
    const countLabel=node('label','Independent exposures per pose ');
    countLabel.append(repeats);
    panel.append(node('h4','Counting time and background calibration'),
      node('p','This planning model uses three trigger totals with both rates unknown. Each exposure lasts '+fmt(1000*g.seconds)+
        ' ms per pose. Changing the count here starts no simulations.'),side,countLabel,table,
      node('p','SD means standard deviation for a locally unbiased distance estimate under the assumed response. The ranges span possible outcomes of the unknown calibration events. These bounds do not describe realized errors, confidence intervals or fits using energy and strip information.','muted'));
    side.onchange=showInformation;repeats.oninput=showInformation;showInformation();
  }
  if(data.marked_pose_range){
    const g=data.marked_pose_range;
    const displayFit=m=>m.best.map(r=>r.source_mm?r.side+' '+fmt(r.distance_mm)+' mm'+
      (r.local?' (local SD '+fmt(r.local.sd_mm)+' mm)':' (boundary)'):'Unconstrained').join(' or ')||m.status;
    panel.append(node('h4','Energy and contact information in reserved cobalt observations'),
      sourceStudyRows(['Simulated XYZ (mm)','Triggers A / B− / B+','Unknown','Totals alone','Energy and contacts'],
        g.cases.map(c=>[c.source_mm.map(fmt).join(', '),c.marked.observed.join(' / '),c.marked.unknown.join(' / '),
        displayFit(c.totals),displayFit(c.marked)])),
      node('p','Equal parent counts and no background. Cases reuse some views. An endpoint can be the exact answer because of the imposed range limits. Local standard deviations omit side and segment changes.','muted'));
  }
  if(data.interior_measurement){
    const g=data.interior_measurement,r=g.report;
    panel.append(node('h4','Independent interior exposure'),
      node('p','Each pose uses '+fmt(1000*g.seconds)+' ms. The fit uses the combined counts. The simulated position ('+
        g.source_mm.map(fmt).join(', ')+') mm enters the error calculation after the fit.'),
      sourceStudyRows(['Pose',...g.fields],g.counts.map((row,i)=>[['A','B−','B+'][i],...row])),
      node('p','Known-only fit — '+r.status.replaceAll('_',' ')+'. Range result — '+r.region.replaceAll('_',' ')+'.'));
    if(r.maxima.length)panel.append(sourceStudyRows(['Best fit XYZ (mm)','Range (mm)','Range error (mm)','Position error (mm)'],
      r.maxima.map((m,i)=>[m.source_mm.map(fmt).join(', '),fmt(m.distance_mm),
        fmt(g.errors[i].distance_error_mm),fmt(g.errors[i].position_error_mm)])));
    if(!data.paired_range_comparison&&data.pose_range_response){
      panel.append(sourceStudyRangeTable(data.pose_range_response.profiles,[['Interior',r]]));
    }
    panel.append(node('p','The isolated count model uses '+fmt(100*r.confidence)+'% simultaneous limits. '+
      (r.region==='background_permitted'?'Background alone remains possible, leaving both rays unconstrained.':
        'True position retained — '+(g.retains_source==null?'undecided':g.retains_source?'yes':'no')+'.'),'muted'));
  }
  if(data.measured_mark_range){
    const g=data.measured_mark_range, envelope=g.completion;
    panel.append(node('h4','Independent fit with measured energy and contacts'),
      node('p','Known triggers by pose — '+g.observed.join(' / ')+'. Unknown parents — '+g.unknown.join(' / ')+'.'));
    if(g.status==='known_only'){
      panel.append(sourceStudyRows(['XYZ (mm)','Range (mm)','Co (Bq)','Initial Ba mean (/s)','Local SD (mm)','Range error (mm)'],
        g.best.map((m,i)=>[m.source_mm.map(fmt).join(', '),fmt(m.distance_mm),fmt(m.co_Bq),fmt(m.mean_ba_per_s),
          m.local?fmt(m.local.sd_mm):'Boundary',fmt(g.errors[i].distance_error_mm)])));
    }else panel.append(node('p','No unique source range is available. '+g.status.replaceAll('_',' ')+'.'));
    if(envelope.retained)panel.append(sourceStudyRows(['Possible side','Segment (mm)'],
      envelope.retained.map(x=>[x.side,x.distance_mm.map(fmt).join(' – ')])));
    panel.append(node('p','Unknown-parent calculation — '+envelope.status.replaceAll('_',' ')+
      '. The retained segments bound the effect of missing marks. They have no statistical coverage level.','muted'));
  }
  if(data.interior_stream){
    const g=data.interior_stream;
    panel.append(node('h4','Continuous readout of the same interior exposure'),
      node('p','Each view includes the readout tail for a total of '+fmt(g.live_time_ns/1e6)+' ms. The isolated range fit uses independent parent responses.'),
      sourceStudyRows(['View','Closed triggers','Closed candidates','Missing currents','Final count'],
        Object.entries(g.views).map(([key,r])=>[key,r.committed,r.committed_candidates,r.missing,r.count??'Open'])),
      node('p','A missing current leaves only the preceding closed triggers available. Continuous counts include overlaps and electronics noise.','muted'));
  }
  if(data.stream_mark_range){
    const g=data.stream_mark_range;
    panel.append(node('h4','Continuous three-view range'),
      node('p','Fit status — '+g.status.replaceAll('_',' ')+'. The fit uses all accepted trigger cards, including records without energy estimates.'));
    if(g.best.length)panel.append(sourceStudyRows(['Range (mm)','Co (Bq)','Initial Ba (/s)','Position error (mm)','Views outside calibration'],
      g.best.map((m,i)=>[m.distance_mm==null?'Unconstrained':fmt(m.distance_mm),fmt(m.co_Bq),
        fmt(m.ba_initial_per_s),g.errors[i]?fmt(g.errors[i].position_error_mm):'—',
        m.views.flatMap((v,j)=>v.inside?[]:[['A','B−','B+'][j]]).join(', ')||'None'])));
    if(g.segments?.length&&g.best.length){
      const detail=node('details');
      detail.append(node('summary','Compare both rays by segment'),
        sourceStudyRows(['Ray','Segment','Status','Score gap','Paired simulation SE','Expected missing currents'],
          g.segments.map(m=>[m.side,m.index+1,m.status.replaceAll('_',' '),fmt(m.score_gap),fmt(m.paired_reference_se),
            fmt(m.views.reduce((sum,v)=>sum+v.unavailable[0]+v.unavailable[1],0))])));
      panel.append(detail,node('p','The paired standard error measures simulation variability in the score gap. The inferred range remains conditional on the electronics and available currents.','muted'));
    }
  }
  if(data.paired_range_comparison){
    const g=data.paired_range_comparison;
    const labels={counts:'Isolated counts',marked:'Isolated energy and contacts',continuous:'Continuous readout'};
    const rows=[];
    for(const side of ['left','right']){
      const trial=g[side];
      for(const [key,m] of Object.entries(trial.methods)){
        const note=[m.status,m.region,m.completion].filter(Boolean).join(' · ').replaceAll('_',' ');
        for(const fit of (m.solutions.length?m.solutions:[{}])){
          const position=fit.side?fit.side+(fit.correct_side?'':' (wrong side)'):'—';
          const metric=x=>x==null?'—':fmt(x);
          rows.push([side,labels[key],position,metric(fit.distance_error_mm),metric(fit.position_error_mm),
            metric(fit.co_error_Bq),note+(m.solutions.length>1?' · tied':'')]);
        }
      }
    }
    panel.append(node('h4','Matched left and right sources'),
      node('p','The two positions share the same distance, activity, birth times, initial background and noise. Each error is the estimate minus the true value. Position error is the three-dimensional separation.'),
      sourceStudyRows(['True side','Method','Fitted side','Range error (mm)','Position error (mm)','Co error (Bq)','Status'],rows),
      sourceStudyRows(['Method','Left − right range (mm)','Left − right Co (Bq)'],
        Object.entries(g.comparisons).map(([k,c])=>[labels[k],c.left_minus_right_mm==null?'Unavailable':fmt(c.left_minus_right_mm),
          c.left_minus_right_Bq==null?'Unavailable':fmt(c.left_minus_right_Bq)])),
      node('p','A difference requires one estimate on each side. The shared inputs make the two observations correlated. This pair cannot determine interval coverage.','muted'));
    if(g.count_intervals&&data.pose_range_response){
      const cases=Object.entries(g.count_intervals).map(([side,report])=>{
        const fit=g[side].methods.counts;
        const outcome=fit.region==='background_permitted'?'unconstrained':
          fit.retains_source==null?'undecided':fit.retains_source?'truth retained':'truth excluded';
        return [side+' · '+outcome,report];
      });
      panel.append(node('h5','Distances allowed by isolated counts'),
        sourceStudyRangeTable(data.pose_range_response.profiles,cases),
        node('p','The first column identifies the true side. Each ray uses the same simultaneous limits. A full width leaves the entire modeled distance possible. Undecided segments remain open and are shown separately.','muted'));
    }
  }
  for(const g of [data.position_mark_response,data.matched_cross_response].filter(Boolean)){
    const coords=k=>g.columns[k].position_mm.map(fmt).join(', ');
    const span=r=>r[0]===r[1]?fmt(r[0]):r.map(fmt).join(' – ');
    const paired=!!g.contrasts;
    panel.append(node('h4',paired?'Matched off-axis cobalt responses':'Isolated cobalt calibration by incident position'),
      sourceStudyRows(['Local XYZ (mm)','Input','Parents','Known triggers',paired?'Unknown':'Effective triggers','Trigger mass (%)'],
        g.order.map(k=>{
          const c=g.columns[k];
          return [coords(k),c.source||'guided',c.parents,c.triggers,paired?c.unknown:fmt(c.effective_triggers),span([100*c.mass,100*(c.mass+c.missing)])];
        })),
      node('p',paired?'Each row uses the same original emissions. Sampling fluctuations account for pairing by decay and for both photon guides.':
        'The first comparison scales measured energy and contacts by the direct interaction probability. The second compares the distribution among known triggers. Angle and distance both change.'),
      sourceStudyRows(['From XYZ (mm)','To XYZ (mm)','Comparison','Difference','With missing signals','Sampling RMS'],
        (g.contrasts||g.comparisons).flatMap(pair=>['response','shape'].map(key=>{
          const v=pair[key];
          return [coords(pair.first||pair.anchor),coords(pair.second||pair.target),key==='response'?'Per direct interaction':'Given a trigger',
            fmt(v.distance),span(v.completion),fmt(v.sampling_rms)];
        }))),
      node('p','Differences and root mean square sampling fluctuations are dimensionless. The ranges cover unresolved marks only. The guided positions share emissions.','muted'));
  }
  if(data.background_controls){
    const cases=data.background_controls.cases;
    panel.append(node('h4','Initial barium compatibility on cobalt-only controls'),
      sourceStudyRows(['Configured XYZ (mm)','Known triggers','Unknown','Upper p-value','Background test'],
        cases.map(c=>[c.source_mm.map(fmt).join(', '),c.observed.join(' / '),c.unknown.join(' / '),
          c.p_upper.toPrecision(4),c.decision.replaceAll('_',' ')])),
      node('p','Each control is evaluated at the '+fmt(100*cases[0].alpha)+'% level. They share one reference. Rejecting the barium model does not identify an isotope or determine distance.','muted'));
  }
  if(data.midpoint){
    const cases=data.midpoint.cases,rows=[],reports=[],rates=[];
    const intervals=(group,key)=>{
      if(group.some(v=>v.status==='undecided'))return 'Undecided';
      const spans=group.filter(v=>v[key]).map(v=>[v[key][0],v[key][1]??Infinity]).sort((a,b)=>a[0]-b[0]);
      const parts=[];
      for(const [lo,hi] of spans){
        const last=parts.at(-1);
        if(last&&lo<=last[1])last[1]=Math.max(last[1],hi);
        else parts.push([lo,hi]);
      }
      return parts.map(([a,b])=>fmt(a/1000)+' – '+(b===Infinity?'∞':fmt(b/1000))).join(' or ')||'None';
    };
    for(const c of cases){
      const label=c.side?c.side+' · '+fmt(Math.hypot(...c.source_mm))+' mm':'Ba only',p=c.point;
      reports.push([label,c.region]);
      const best=p.best.map(v=>v.source_mm?v.side+' · '+fmt(v.distance_mm)+' mm':'No cobalt').join(' or ');
      const outcome=c.region.status==='background_permitted'?'No Co location established':c.region.status.replaceAll('_',' ');
      rows.push([label,p.observed.join(' / '),p.unknown.join(' / '),best||p.status.replaceAll('_',' '),
        outcome,c.joint_retained==null?'Undecided':c.joint_retained?'Yes':'No']);
      for(const [ray,group] of Object.entries(c.region.regions)){
        rates.push([label,ray,intervals(group,'co_Bq'),intervals(group,'mean_ba_per_s')]);
      }
    }
    panel.append(node('h4','Joint position and activity regions'),
      node('p','A best fit can assign a cobalt position even for barium alone. If background alone remains possible, no cobalt location is established. The joint check tests both configured rates and the source position when present.'),
      sourceStudyRows(['Observation','Triggers','Unknown','Known fit','Outer region','Joint inputs retained'],rows),
      sourceStudyRangeTable(data.pose_range_response.profiles,reports),
      sourceStudyRows(['Observation','Ray','Co (kBq)','Mean Ba (thousand/s)'],rates),
      node('p',fmt(100*cases[0].region.confidence)+'% nominal simultaneous bounds for isolated observations within the two-ray model. Rates are separate projections. All cases share the same barium signals and do not measure coverage.','muted'));
  }
  if(data.aligned_cobalt_response){
    panel.append(node('h4','Aligned cobalt calibration with shared emissions'),
      sourceStudyRows(['Local XYZ (mm)','Pilot triggers','Guided parents','Known triggers','Effective triggers','Unknown','Trigger mass (%)'],
        Object.values(data.aligned_cobalt_response.columns).map(c=>[c.position_mm.map(fmt).join(', '),c.prior_triggers,
          c.parents,c.triggers,fmt(c.effective_triggers),c.unknown,c.missing?[100*c.mass,100*(c.mass+c.missing)].map(fmt).join(' – '):fmt(100*c.mass)])),
      node('p','This calibration pairs the three aligned locations with the four off-axis locations by decay. The independent right-near archive is unchanged. The earlier position fits use the original pilot columns.','muted'));
  }
  if(data.position_pair){
    const rows=[];
    for(const c of data.position_pair.cases){
      const origin=c.side+' · '+fmt(c.distance_mm);
      const inputs=[origin,c.observed.join(' / '),c.unknown.join(' / ')];
      const segments=c.completion?.retained;
      const kept=segments?['left','right'].map(side=>segments.filter(r=>r.side===side).length).join(' / '):'—';
      if(!c.best.length)rows.push([...inputs,c.status,'—','—','—','—',kept]);
      c.best.forEach((fit,i)=>{
        const err=c.errors[i];
        rows.push([...inputs,fit.source_mm?fit.side+' · '+fmt(fit.distance_mm):'No cobalt',
          fmt(err?.distance_error_mm),fmt(err?.position_error_mm),fmt(fit.co_Bq),fmt(fit.local?.sd_mm),kept]);
      });
    }
    panel.append(node('h4','Paired positions with eight calibrated detector responses'),
      sourceStudyRows(['Truth (mm)','Triggers','Unknown','Known fit (mm)','Range error (mm)','Position error (mm)',
        'Co (Bq)','Local SD (mm)','Segments left / right'],rows),
      node('p','The three views use isolated first triggers. The two positions share clocks and barium signals. Local errors condition on the chosen segment. Retained segments account for unresolved signals alone.','muted'));
  }
  if(data.paired_prefix){
    const g=data.paired_prefix,rows=[];
    for(const [side,c] of Object.entries(g.cases)){
      const counts=c.views.map(v=>v.committed).join(' / ');
      if(!c.best.length)rows.push([side,counts,c.status,'—','—','—','—']);
      c.best.forEach((fit,i)=>{
        const err=c.errors[i];
        rows.push([side,counts,fit.status.replaceAll('_',' ')+(c.best.length>1?' · tied':''),
          fit.source_mm?fit.side+' · '+fmt(fit.distance_mm):'—',fmt(err?.radial_mm),fmt(err?.position_mm),fmt(fit.co_Bq)]);
      });
    }
    panel.append(node('h4','Conditional fit before the missing input'),
      node('p','View A stops at '+fmt(g.horizon.watermark_ns/1e6)+' ms for both observations and all '+
        g.references+' calibration entries. Only committed cards enter. Both B views keep their full clocks.'),
      sourceStudyRows(['True side','Cards A / B− / B+','Status','Ray and range (mm)','Range error (mm)','Position error (mm)','Co (Bq)'],rows),
      node('p','The full counts at A remain unknown. The fit holds the cutoff fixed. Extrapolated rates lie outside the simulated calibration support.','muted'));
  }
  if(data.pose_range_profile){
    const g=data.pose_range_profile;
    panel.append(node('h4','Range fit to isolated decay measurements'),
      sourceStudyRows(['Simulated XYZ (mm)','Best fit XYZ (mm)','Distance (mm)','Co (kBq)','Unknown','Allowed range'],
        g.cases.map(c=>[position(c.example),c.maxima.map(m=>m.source_mm.map(fmt).join(', ')).join(' or ')||c.status,
          c.maxima.map(m=>fmt(m.distance_mm)).join(' or ')||'—',
          c.maxima.map(m=>fmt(m.fit.cobalt_Bq/1000)).join(' or ')||'—',c.unknown.reduce((s,n)=>s+n,0),
          c.region==='both_entire_rays'?'Both full segments':'Unresolved'])),
      node('p','Point fits use known measurements only. A background-only solution within the simultaneous limits leaves the entire modeled interval possible on both rays. Neither endpoint bounds the distance outside this model.','muted'));
    if(data.pose_range_response&&g.cases.length&&g.cases.every(c=>c.region==='both_entire_rays')){
      panel.append(sourceStudyRangeTable(data.pose_range_response.profiles,[['All '+g.cases.length+' cases',g.cases[0]]]));
    }
  }
  if(data.cobalt_direct_parent){
    const g=data.cobalt_direct_parent,pct=x=>(100*x).toFixed(4)+'%';
    panel.append(node('h4','Direct interactions per Co-60 decay'),
      node('p','Each position uses the same '+g.parents+' simulated emissions. The calculation keeps the directions and energies of all photons in each decay together.'),
      sourceStudyRows(['Local XYZ (mm)','At least one ± sampling error','One photon','Multiple photons','Mean photons per decay'],
        Object.entries(g.summary).map(([k,r])=>['('+g.positions_mm[k].join(', ')+')',pct(r.any)+' ± '+pct(r.sampling_se),
          pct(r.one),pct(r.multiple),r.expected_photons.toFixed(6)])),
      sourceStudyRows(['World XYZ (mm)','A share','B− share','B+ share'],
        Object.entries(g.poses).map(([k,p])=>[position(k),...p.equal_time.map(pct)])),
      node('p','The equal-time shares count decays with a direct Ge interaction. Earlier scattering, secondary entry and electronic selection are outside this model. Errors here describe sampling of emissions only.','muted'));
  }
  if(data.pooled_pose_response){
    const g=data.pooled_pose_response;
    const interval=x=>x?x.map(v=>v==null?'unbounded':fmt(v/1000)).join(' to '):'—';
    panel.append(node('h4','Calibrated trigger response across poses'),
      node('p','Each measured category has a common scale multiplying the direct probability per decay. The predictions use the calibration halves. The observed counts use the reserved halves.'),
      sourceStudyRows(['Local XYZ (mm)','Reserved decays','Predicted triggers','Observed triggers','Unknown'],
        Object.entries(g.reserved).map(([k,r])=>['('+g.positions_mm[k].join(', ')+')',r.n,fmt(r.expected.trigger),r.actual.trigger,r.unknown])),
      node('h4','Source estimates and allowed rates'),
      node('p','The maximum uses known trigger frequencies. A category absent from both calibration samples can prevent a point estimate. The ranges allow calibration uncertainty and unresolved outcomes at the fixed direct probabilities.'),
      sourceStudyRows(['Simulated XYZ (mm)','Highest likelihood (mm)','Estimated Co (kBq)','Allowed distance (mm)','Unknown'],
        g.cases.map(c=>[position(c.example),c.highest.length?positions(c.highest):'Unavailable',
          c.highest.map(k=>fmt(c.fits[k].known.cobalt_Bq/1000)).join(' / ')||'—',c.distances_mm.map(fmt).join(' or ')||'—',
          c.unknown.reduce((a,b)=>a+b,0)])),
      sourceStudyRows(['Case','Candidate XYZ (mm)','Co (kBq)','Initial Ba (thousand/s)','Region','Point fit'],
        g.cases.flatMap(c=>Object.entries(c.fits).map(([k,f])=>[c.case_id,position(k),interval(f.region.cobalt_Bq),
          interval(f.region.initial_barium_mean_rate_per_s),f.region.status,f.known.status]))),
      node('p','Each region uses a '+fmt(100*g.confidence)+'% per-case construction. Transfer of measured efficiencies across poses is an assumption. The initial Ba rate is averaged over the exposure.','muted'));
  }
  if(data.continuous_source_clock){
    const g=data.continuous_source_clock,views=Object.values(g.views),select=node('select'),table=node('div');
    for(const key of Object.keys(views[0].cobalt))select.add(new Option(position(key)+' mm',key));
    select.setAttribute('aria-label','Candidate cobalt source position');
    function showClock(){
      table.replaceChildren(sourceStudyRows(['Case','Pose','State','Input until (ms)','ADC frames','Committed triggers','Mean Co starts','Mean Ba starts'],
        views.map(v=>[v.case_id,['A','B−','B+'][v.pose],v.observation.open?'Open':'Complete',
          (v.observation.watermark_ns/1e6).toFixed(6),v.observation.frames,v.observation.committed,
          fmt(v.cobalt[select.value].known),fmt(v.background.known)])));
    }
    select.onchange=showClock;
    panel.append(node('h4','Continuous readout by exposure'),
      node('p','The live window includes the readout tail. An open record stops at its first unavailable current and retains the earlier trigger decisions. Choose a Co-60 position to compare expected current starts.'),
      select,table,node('p','Current starts include only available detector responses. Several currents can overlap and produce a single trigger. Missing calculations carry no position score.','muted'));
    showClock();
  }
  if(data.weighted_source_clock){
    const g=data.weighted_source_clock,local=b=>'('+b.position_mm.map(fmt).join(', ')+')';
    panel.append(node('h4','Off-axis Co-60 calibration'),
      sourceStudyRows(['Local XYZ (mm)','Simulated decays','With Ge deposits','Zero deposits','Weighted deposit probability'],
        Object.values(g.banks).map(b=>[local(b),b.n,b.positive,b.zero,fmt(100*b.positive_mass)+'%'])),
      sourceStudyRows(['View','Candidate XYZ (mm)','Local XYZ (mm)','Mean decays with Ge deposits in window'],
        g.updates.map(u=>[u.view,position(u.point),local(g.banks[u.bank]),fmt(u.expected_deposits)])),
      node('p','These two calibration sets use preferential photon directions. The probabilities include the angular weights of complete decays. Expected deposits precede charge transport and electronic triggering.','muted'));
  }
  if(data.continuous_pose_rank){
    const g=data.continuous_pose_rank,keys=Object.keys(g.cases[0].by_point);
    if(g.status==='weighted_continuous_comparison'){
      panel.append(node('h4','Effect of the off-axis calibration'),
        node('p',g.changed+' reference inputs changed and '+g.reused+' were reused. Both comparisons use the same observations, backgrounds, noise and cutoffs.'),
        sourceStudyRows(['Case','Previous retained XYZ (mm)','Updated retained XYZ (mm)'],
          g.cases.map(c=>[c.case_id,positions(c.prior_retained),positions(c.retained)])));
    }
    panel.append(node('h4','Three-view comparison at controlled rates'),
      node('p','The reference model uses '+fmt(g.co_Bq/1000)+' kBq of Co-60 and an initial Ba-137m rate of '+
        fmt(g.ba_initial_per_s/1000)+' thousand decays per second. It compares trigger times, energy categories and collecting contacts over the same measured windows.'),
      sourceStudyRows(['Simulated XYZ (mm)','Triggers A / B− / B+','Retained XYZ (mm)','Range (mm)','Includes simulated position'],
        g.cases.map(c=>[position(c.example),Object.values(c.views).map(v=>String(v.committed)+(v.open?'*':'')).join(' / '),
          positions(c.retained),c.distances_mm.map(fmt).join(' or ')||'None',c.contains_example?'Yes':'No'])),
      sourceStudyRows(['Case',...keys.map(k=>position(k)+' mm')],
        g.cases.map(c=>[c.case_id,...keys.map(k=>rank(c.by_point[k]))])),
      node('p','* Open window. Each entry in the second table is an inclusive upper rank among the observation and 19 references. Only 1 / 20 excludes a point. These ranks describe the fixed simulation model and do not measure the probability of a source location.','muted'));
  }
  if(data.continuous_rate_profile){
    const g=data.continuous_rate_profile;
    panel.append(node('h4','Joint source and background rate fit'),
      node('p','The local response model uses all three views and fits both rates for each candidate. A lower squared distance means a closer match to the measured trigger patterns.'),
      sourceStudyRows(['Case','Simulated XYZ (mm)','Lowest score XYZ (mm)','Range (mm)','Comparison'],
        g.cases.map(c=>[c.case_id,position(c.example),c.lowest.length?positions(c.lowest):'Unavailable',
          c.lowest.map(k=>fmt(c.distance_mm[k])).join(' or ')||'—',c.status.replaceAll('_',' ')])),
      sourceStudyRows(['Case','Candidate XYZ (mm)','Co (kBq)','Initial Ba (thousand/s)','Fixed score','Fitted score','Gap','Paired error','Fit support'],
        g.cases.flatMap(c=>Object.entries(c.fits).map(([k,f])=>[c.case_id,position(k),
          f.co_Bq==null?'—':fmt(f.co_Bq/1000),f.ba_initial_per_s==null?'—':fmt(f.ba_initial_per_s/1000),
          fmt(f.controlled_distance),fmt(f.squared_distance),fmt(f.gap),fmt(f.paired_reference_se),
          (f.outside?.length?'Extrapolated at '+f.outside.join(', '):f.status.replaceAll('_',' '))+(f.boundary?' (zero rate)':'')]))),
      node('p','Extrapolation means at least one predicted pair of current counts falls outside the simulated range. The paired standard error measures sensitivity of the score gap to the '+g.replicates+' shared simulation replicates. It excludes measurement and calibration uncertainty.','muted'));
  }
  if(data.inventory_pose){
    const study=data.inventory_pose,s=study.summary;
    const display=(row,key)=>row.views.map(id=>study.recordings[id][key]??'Open').join(' / ');
    panel.append(node('h4','Three views with initial Ba-137m'),
      node('p','With Cs-137 in secular equilibrium at the start, '+s.deaths+' initial Ba-137m decays produced '+
        s.in_window+' signal groups in the readout windows. '+s.closed+' complete recordings contain '+
        s.closed_triggers+' triggers and '+s.closed_candidates+' candidates.'),
      sourceStudyRows(['Cobalt XYZ (mm)','Ba groups A / B− / B+','Empty start triggers','Equilibrium triggers','Candidates recorded'],
        study.cases.map(r=>[position(r.example),display(r,'in_window'),display(r,'prior_count'),display(r,'count'),display(r,'candidates')])),
      node('p','The two runs share the same new parent decays and noise. Open recordings show only candidates observed before the first missing signal.','muted'));
    const clock=study.activity_clock;
    if(clock){
      const b=clock.budget;
      panel.append(node('h5','Initial inventory and new daughters'),
        node('p','At '+fmt(b.cs_Bq/1000)+' kBq of Cs-137, the initial Ba-137m rate starts at '+fmt(b.initial_rate_per_s/1000)+
          ' thousand decays/s and averages '+fmt(b.initial_average_per_s/1000)+' over '+fmt(b.exposure_ns/1e6)+' ms. '+
          'The empty start has no initial inventory. Both starts include the same new families.'),
        sourceStudyRows(['Expected Ba-137m decays per view','During exposure','During '+fmt((b.live_ns-b.exposure_ns)/1000)+' µs tail'],
          [['Initial inventory',fmt(b.initial_deaths),'Input stopped'],['New Cs-137 families',fmt(b.new_by_stop),fmt(b.new_in_tail)]]),
        sourceStudyDetails('Source clocks for all views',section=>{
          section.append(node('p','The model uses '+fmt(100*b.feed)+'% isomer feeding and a '+fmt(b.lifetime_ns/1e9)+' s mean lifetime. '+
            'The last three columns use the actual Cs birth times and average over the possible daughter decays. All values cover the planned clock even if the electronics record is open.'),
            sourceStudyRows(['View','Empty start','With inventory','Cs births','Initial Ba deaths','Mean new by stop','Mean new in tail','Chance of any new Ba decay through tail'],
              Object.entries(clock.views).map(([id,v])=>[id,v.empty_status,v.status,String(v.cs_births),String(v.initial_deaths),
                fmt(v.new_by_stop),fmt(v.new_in_tail),fmt(100*v.any_new)+'%'])));
        }),
        node('p','These are nuclear decays. Transport, energy loss and the shared electronics determine which signals produce triggers.','muted'));
    }
  }
  if(data.mixed_pose){
    const study=data.mixed_pose,s=study.summary;
    const display=(row,key)=>row.views.map(id=>study.recordings[id][key]??'Open').join(' / ');
    panel.append(node('h4','Cs-137 and Co-60 · three views'),
      node('p','Cs-137 stays at ('+study.cesium_world_mm.join(', ')+') mm. With no initial daughters, '+s.in_window+
        ' of '+s.original_drift_groups+' cesium signal groups enter the readout. '+s.after_window+' start after it ends.'),
      sourceStudyRows(['Cobalt XYZ (mm)','Cs groups A / B− / B+','Co alone','Mixed triggers','Retained positions (mm)'],
        study.cases.map(r=>[position(r.example),display(r,'cesium_in_window'),display(r,'prior_count'),display(r,'count'),positions(r.retained)])),
      node('p',s.reused+' recordings reused and '+s.recalculated+' recalculated with the original noise. Open records have no final count. This comparison cannot identify an isotope from an individual trigger.','muted'));
  }
  if(data.continuous_pose){
    const study=data.continuous_pose;
    const display=id=>{
      const r=study.recordings[id];
      return r.count==null?'open ('+r.committed+' recorded)':String(r.count);
    };
    panel.append(node('h4','Continuous readout · three views'),
      node('p','The same emissions now share a continuous 34-channel readout in each view. Counts include all accepted triggers before candidate selection.'),
      sourceStudyRows(['Simulated source (mm)','A / B− / B+','Retained positions (mm)','Distances (mm)'],
        study.cases.map(r=>[position(r.example),r.views.map(display).join(' / '),positions(r.retained),
          r.distances_mm.map(fmt).join(' or ')||'No retained radius'])),
      node('p','An open view stops before a missing current and supplies no full count. The isolated decision rule is exploratory here because overlapping pulses can change trigger counts.','muted'));
  }
  if(data.equal_time){
    const study=data.equal_time,s=study.summary;
    const counts=rows=>rows.map(b=>b[0]===b[1]?String(b[0]):b.join('–')).join(' / ');
    panel.append(node('h4','Equal live times · independent Co-60 samples'),
      node('p','Each view lasts '+fmt(1000*study.exposure_seconds)+' ms. Each case uses its own decays at A, B− and B+. The decision uses only the triggered-parent counts and the saved calibration.'),
      sourceStudyRows(['Simulated source (mm)','A / B− / B+','Retained positions (mm)','Distances (mm)'],
        study.cases.map(r=>[position(r.example),counts(r.counts),positions(r.retained),
          r.distances_mm.map(fmt).join(' or ')||'No retained radius'])),
      node('p',s.single_correct_radius+' of '+s.cases+' cases retained only the correct distance. '+
        s.unique_correct+' retained only the correct position. '+s.unique_wrong+' selected a wrong position alone.'),
      node('p','Count ranges include unresolved currents. The model uses isolated parents and a constant rate. A single case per position cannot establish interval coverage.','muted'));
  }
  if(data.three_pose){
    const study=data.three_pose;
    const counts=rows=>rows.map(b=>b[0]===b[1]?String(b[0]):b.join('–')).join(' / ');
    panel.append(node('h4','Three detector poses · isolated Co-60'),
      node('p','Counts are in detector order A, B−, B+ at '+study.poses.map(p=>'('+p.join(', ')+')').join(', ')+
        ' mm. Both B poses turn 180° around Y. The comparison uses the same poses for all four possible sources.'),
      sourceStudyRows(['Simulated source (mm)','A / B− / B+','Retained positions (mm)','Distances (mm)'],
        study.cases.map(r=>[position(r.example),counts(r.counts),positions(r.retained),
          r.distances_mm.map(fmt).join(' or ')||'No retained radius'])),
      node('p','The three views require equal numbers of emitted parents. Rows share simulated blocks and cannot measure coverage. The mixed one-view result is separate.','muted'));
  }
  if(data.two_pose){
    const count=b=>b[0]===b[1]?String(b[0]):b.join('–');
    const pair=r=>count(r.first)+' / '+count(r.second);
    panel.append(node('h4','Two detector poses · separate Co-60 examples'),
      node('p','Each row assumes a known direction and two possible distances. Pose A is at the origin. Pose B is turned 180° around Y. Both exposures have the same unknown number of emitted parents.'),
      sourceStudyRows(['Centre B (mm)','Calibration near / far','Observed A / B','Retained at A (mm)','Distance (mm)'],
        data.two_pose.cases.map(r=>['('+r.centre_b_mm.join(', ')+')',pair(r.calibration),pair(r.observation),
          positions(r.retained),r.distances_mm.map(fmt).join(' or ')])),
      node('p','Both examples place the nearer point at A. These use existing isolated decays. The original mixed recording has only one view.','muted'));
  }
  if(data.strip_profile){
    const s=data.strip_profile;
    const fraction=range=>range?range.map(v=>(100*v).toFixed(2)+'%').join(' – '):'Excluded';
    panel.append(node('h4','Co-60 activity fraction from strips and guards'),
      node('p',s.observed.counts[0]+' accepted triggers from '+s.observed.parents+
        ' parent decays. The table shows the allowed Co-60 share of total activity at each position.'),
      sourceStudyRows(['Cobalt XYZ (mm)','Fixed simulated responses','Including calibration uncertainty'],
        Object.keys(s.positions_mm).map(id=>[position(id),fraction(s.fixed_bank.profiles[id].interval),
          fraction(s.finite_calibration.profiles[id].interval)])),
      node('p','With calibration uncertainty, retained distances from the centre (mm) are '+
        (s.finite_calibration.distance_set_mm.map(fmt).join(' or ')||'unavailable')+'.'),
      node('p','These '+fmt(100*s.confidence)+'% simultaneous bounds assume isolated parents, fixed phase, no noise and at most one card per decay. '+
        s.cesium.unknown+' Cs-137 outcomes remain open. Continuous readout and pulse overlap are shown separately below.','muted'));
  }
  if(data.prompt){
    const {census,summary,observed,independent}=data.prompt;
    const outcome=r=>r.upper_rank!=null?rank(r)+(r.status==='excluded'?' excluded':' retained'):
      (r.status==='retained_for_all_completions'?'Retained':'Unresolved')+' ('+r.missing+' incomplete)';
    panel.append(node('h4','Mixed positions with early Cs-137 signals'),
      node('p',census.early+' of '+census.groups+' signal groups from '+census.parents+
        ' cesium decays can enter this recording. The comparison reused '+summary.reused+' readouts, calculated '+
        summary.simulated+' with new signals and left '+summary.unavailable+' unavailable.'),
      node('p','Cobalt positions still possible in mm are '+positions(observed.possible)+
        '. The two activity columns give Cs-137 / Co-60 in kBq.'),
      sourceStudyRows(['Cobalt XYZ (mm)',rates('as_configured'),rates('exchange_activities')],
        Object.keys(data.positions_mm).map(id=>[position(id),outcome(observed.tests.as_configured[id]),
          outcome(observed.tests.exchange_activities[id])])),
      node('p','Ranks above 1 / 20 are retained. Unresolved entries have missing signals. These positions cannot be excluded.','muted'),
      sourceStudyRows(['Independent case','Possible positions (mm)'],independent.map(r=>
        [r.case_id,r.status==='available'?positions(r.possible):'Missing charge response'])));
  }
  panel.append(node('h4',data.prompt?'Original reference without early Cs-137 signals':'Mixed-source position and activity'),
    node('p','Retained cobalt positions in mm are '+positions(obs.projection.retained)+
      '. Distances from the detector centre in mm are '+(obs.projection.distance_set_mm.map(fmt).join(' or ')||'unavailable')+'.'),
    node('p','Of '+(obs.counts[0]+obs.counts[1])+' accepted triggers, '+obs.counts[0]+
      ' had a collecting X strip from 1 to 8 and '+obs.counts[1]+' did not. Column headers give Cs-137 / Co-60 activity in kBq.'),
    sourceStudyRows(['Cobalt XYZ (mm)',rates('as_configured'),rates('exchange_activities'),'Compatible activity (kBq)'],
      Object.keys(data.positions_mm).map(id=>[position(id),rank(obs.as_configured[id]),rank(obs.exchange_activities[id]),
        obs.projection.compatible_assignments[id].map(rates).join(' or ')||'Excluded'])),
    node('p','A rank above 1 / 20 retains that combination. Each rank compares the observed counts with 19 simulated pairs. It does not give a source probability.','muted'),
    node('p','The time of birth '+clock.parent_count+' gives a total activity estimate of '+fmt(clock.mle_Bq/1000)+
      ' kBq. The '+fmt(100*clock.confidence)+'% timing interval is '+clock.interval_Bq.map(x=>fmt(x/1000)).join(' to ')+
      ' kBq. It applies only to total activity.'),
    node('h4','Independent physical observations'),
    sourceStudyRows(['Case','Retained positions (mm)','Configured point retained'],
      data.independent.map(r=>[r.case_id,r.status==='available'?positions(r.projection.retained):'Missing charge response',
        r.status==='available'?(r.covered?'Yes':'No'):'Unavailable'])),
    node('p',available.length+' of '+data.independent.length+' independent records have complete currents. '+
      'These results assume a finite library and two assignments of the activity values. Continuous positions and interval coverage remain unresolved.','muted'));
  return panel;
}
async function openSourceStudyResults(){
  if(!sourceStudy||sourceStudyBusy)return;
  const name=sourceStudy.name,generation=sourceStudyGeneration;sourceStudyBusy=true;sourceStudyControls();
  try{
    const reply=await api('/api/workflow/gegi-studies/results?'+new URLSearchParams({name}));
    if(generation!==sourceStudyGeneration||$('gegi-study-name').value!==name)return;
    const target=$('gegi-study-results');target.replaceChildren();
    target.append(node('h3','Saved source-study results'),
      node('p','Task '+reply.status.replaceAll('_',' ')+'. Scientific status: '+sourceStudyText(reply.summary.scientific_status)+'.'),
      ...(reply.single_acquisition_outcome?[sourceStudySingleOutcome(reply.single_acquisition_outcome)]:[]),
      ...(reply.common_line_validation?[sourceStudyLineValidation(reply.common_line_validation)]:[]),
      ...(reply.mixed_position_activity?[sourceStudyMixedActivity(reply.mixed_position_activity)]:[]),
      ...(reply.two_cell_union?[sourceStudyTwoCellUnion(reply.two_cell_union,reply.two_cell_adc,reply.two_cell_transfer,reply.two_cell_predictions,reply.two_cell_terminal)]:[]),
      ...(reply.quiet_clock?[sourceStudyQuietClock(reply.quiet_clock,reply.quiet_trigger)]:[]),
      ...(reply.two_cell_recoil?[sourceStudyRecoil(reply.two_cell_recoil)]:[]),
      ...sourceStudyMeasuredProfiles(reply.artifacts),
      ...(reply.clustered_history?[sourceStudyClusterHistory(reply.clustered_history,reply.clustered_linear)]:[]),
      ...(reply.clustered_source_geometry?[sourceStudyClusterCones(reply.clustered_source_geometry,reply.clustered_source_sensitivity,reply.clustered_escape_response,reply.clustered_readout)]:[]),
      ...(reply.population_empty_start?[sourceStudyEmptyStart(reply.population_empty_start)]:[]),
      ...(reply.empty_start_positions?[sourceStudyEmptyPositions(reply.empty_start_positions)]:[]),
      ...(reply.incident_paths?.kind==='gegi_energy_incidence_integral_v1'?[sourceStudyEnergyIntegral(reply.incident_paths)]:[]),
      ...(reply.measured_incident_energy_profile?[sourceStudyEnergyProfile(reply.measured_incident_energy_profile)]:[]),
      ...(reply.measured_incident_finite_source?[sourceStudyFiniteResult(reply.measured_incident_finite_source)]:[]),
      ...(reply.joint_population_source_position?[sourceStudyFiniteResult(reply.joint_population_source_position)]:[]),
      ...(reply.config.source_model==='finite_inventory_parent_population_joint_adc_importance'
        ?[sourceStudyPopulationPositionAction(name)]:[]),
      ...(reply.measured_incident_common_source?[sourceStudyIncidentSource(reply.measured_incident_common_source),
        ...(!reply.measured_incident_finite_source?[sourceStudyFiniteAction(name,reply.measured_incident_common_source)]:[])]:[]),
      ...(!reply.measured_incident_common_source&&reply.artifacts.some(row=>row.binding_status==='bound'&&
        ['gegi_measured_incident_phase_v1','gegi_measured_incident_site_fit_v1'].includes(row.kind))
        ?[sourceStudyIncidentAction(name)]:[]),
      sourceStudySection('Declared inputs',{source_model:reply.config.source_model,run_name:reply.config.run_name,original_trigger_ids:reply.config.original_trigger_ids,source_points:reply.config.source_points}),
      sourceStudySection('Numerical source result',reply.summary),
      ...(reply.population_activity_profile?[sourceStudyPopulationRates(reply.population_activity_profile)]:[]),
      ...(reply.population_zero_marginal?[sourceStudyPopulationRates(reply.population_zero_marginal)]:[]),
      ...(reply.population_rate_selection?[sourceStudyPopulationRates(reply.population_rate_selection)]:[]),
      ...((reply.population_activity_profile||reply.population_zero_marginal)&&!reply.population_rate_selection
        ?[sourceStudyProjectedRateAction(name)]:[]),
      ...(reply.population_selection_refinement?[sourceStudyPopulationIntegral(reply.population_selection_refinement),
        ...sourceStudyMixedRateAction(name,reply.artifacts)]:[]),
      ...(reply.population_importance_integral?[sourceStudyPopulationIntegral(reply.population_importance_integral)]:[]),
      ...((reply.parent_arrival_anchor_refinements||[]).length?[sourceStudyArrivalAnchorRefinements(reply.parent_arrival_anchor_refinements)]:[]),
      ...((reply.parent_arrival_diagnostics||[]).length?[sourceStudyParentArrivals(reply.parent_arrival_diagnostics)]:[]),
      ...(reply.parent_source_mixture?[sourceStudyParentSourceMixture(reply.parent_source_mixture)]:[]),
      ...(reply.photon_fraction_profile?[sourceStudyFractionProfile(reply.photon_fraction_profile)]:[]),
      ...(reply.known_history_diagnostic?[sourceStudySection('Known native-history conditional result',reply.known_history_diagnostic)]:[]),
      ...(reply.finite_background_mixture?[sourceStudyBackgroundMixture(reply.finite_background_mixture)]:[]),
      ...(reply.parent_history_diagnostics||[]).map(row=>sourceStudySection('Complete source-parent result · original ID '+row.original_trigger_id,row)),
      ...(reply.spatial_photon_mixture?[sourceStudySection('Spatial single-photon mixture',reply.spatial_photon_mixture)]:[]),
      ...(reply.independent_event_likelihood?[
        sourceStudySection('Declared isolated-photon conditional model',{
          model_kind:reply.independent_event_likelihood.model_kind,
          model_definition:reply.independent_event_likelihood.model_definition,
          selected_original_trigger_ids:reply.independent_event_likelihood.selected_original_trigger_ids,
          unavailable_factor_original_ids:reply.independent_event_likelihood.unavailable_factor_original_ids,
          observation_partition:reply.independent_event_likelihood.partition_evidence,
          scope:reply.independent_event_likelihood.scope}),
        sourceStudySection('Full selected-group conditional result',reply.independent_event_likelihood.full_joint),
        sourceStudySection('Modeled-subset conditional result',reply.independent_event_likelihood.modeled_subset),
        sourceStudySection('Saved per-event factors',reply.independent_event_likelihood.per_event_factors)]:[]),
      ...(reply.source_comparison?[sourceStudyComparison(reply.source_comparison)]:[]),
      ...reply.m4.filter(r=>r.kind==='gegi_source_position_holdout_v1').map(sourceStudySourceHoldout),
      sourceStudySection('Independent interaction evidence',reply.m4.filter(r=>r.kind!=='gegi_source_position_holdout_v1')),
      sourceStudyDetails('Model support',box=>box.append(sourceStudySection('Supported models and limits',reply.m5))),
      sourceStudyDetails('Saved tasks and reopening',box=>box.append(sourceStudySection('Task records',reply.m6))));
    if(reply.artifacts.length){
      const saved=node('section');saved.append(node('h4','Saved evidence files'));
      for(const entry of reply.artifacts){
        const title=entry.title+' · task '+sourceStudyText(entry.execution_status)+' · scientific status '+sourceStudyText(entry.scientific_status);
        saved.append(sourceStudyDetails(title,box=>{
          const reference=node('p','Saved file: ');reference.append(node('code',entry.ref));
          box.append(reference,sourceStudySection('Saved numerical summary',entry.summary));
        }));
      }
      target.append(saved);
    }
  }catch(error){if(generation===sourceStudyGeneration)sourceStudyStatus(error.message,true);}
  finally{sourceStudyBusy=false;sourceStudyControls();}
}
function candidateStatus(text,error=false){$('gegi-candidate-status').textContent=text;$('gegi-candidate-status').className='notice '+(error?'error':'');}
function candidateModeFields(){
  const duration=$('gegi-candidate-mode').value!=='count';
  $('gegi-candidate-duration-field').hidden=!duration;
  $('gegi-candidate-count-field').hidden=duration;
  $('gegi-candidate-scope').textContent=duration?
    'Choose a positive physical duration; the default is 5 seconds. Radioactive daughter populations use the source equilibrium model; electronics start quiet with zero signal history.':
    'Choose a positive integer number of new parent decays; the default is 100. There are no pre-existing radioactive daughters at acquisition start.';
}
function candidateRunDefaults(){return 'Defaults are 100 new parent decays or 5 physical seconds; runtime and storage depend on the requested acquisition.';}
function invalidateCandidateEstimate(){
  ++candidateEstimateGeneration;$('gegi-candidate-estimate').disabled=false;
  $('gegi-candidate-storage').textContent='Source or planning count changed. Estimate storage again for the current settings. '+candidateRunDefaults();
}
async function estimateCandidateStorage(){
  const generation=++candidateEstimateGeneration,button=$('gegi-candidate-estimate'),target=$('gegi-candidate-storage');
  button.disabled=true;target.textContent='Reading the saved storage reference…';
  try{
    const total_parents=exactInteger($('gegi-candidate-estimate-count').value.trim(),'Storage planning count');
    const fields={total_parents:String(total_parents)};
    for(const source of ['a','b']){
      fields['activity_'+source+'_bq']=$('gegi-candidate-activity-'+source).value.trim();
      for(const axis of ['x','y','z'])fields[source+'_'+axis]=$('gegi-candidate-'+source+'-'+axis).value.trim();
    }
    if(Object.values(fields).some(value=>value===''||!Number.isFinite(Number(value))))throw Error('Enter finite source activities and coordinates.');
    const estimate=await api('/api/workflow/gegi-candidates/estimate?'+new URLSearchParams(fields));
    if(generation!==candidateEstimateGeneration)return;
    const gib=bytes=>(bytes/1024**3).toFixed(2),range=estimate.planning_range_bytes;
    let text=estimate.total_parents.toLocaleString('en-US')+' total source decays: saved candidate core '+gib(range[0])+'–'+gib(range[1])+' GiB. Shared field cache '+gib(estimate.shared_field_cache_bytes)+' GiB, counted once. ';
    const whole=estimate.whole_retained_planning_range_bytes,shared=estimate.whole_retained_with_shared_planning_range_bytes;
    if(whole&&shared)text+='Conditional whole retained run '+gib(whole[0])+'–'+gib(whole[1])+' GiB; including the shared cache and existing external evidence once: '+gib(shared[0])+'–'+gib(shared[1])+' GiB. ';
    else text+='Additional fresh-run records have not been measured. ';
    const pipeline=estimate.complete_pipeline_with_shared_planning_range_bytes;
    if(pipeline)text+='With optional source-plane imaging: '+gib(pipeline[0])+'–'+gib(pipeline[1])+' GiB including the shared waveform calibration once ('+gib(estimate.analysis_extension.shared_calibration_once_bytes)+' GiB). ';
    const runtime=estimate.runtime_prediction?.planning_range_seconds;
    if(runtime)text+='Conditional active processing '+(runtime[0]/3600).toFixed(1)+'–'+(runtime[1]/3600).toFixed(1)+' hours at the measured reference rates. ';
    const pipelineRuntime=estimate.complete_pipeline_runtime_prediction?.planning_range_seconds;
    if(pipelineRuntime)text+='Including optional imaging: '+(pipelineRuntime[0]/3600).toFixed(1)+'–'+(pipelineRuntime[1]/3600).toFixed(1)+' active hours under the same conditional scaling. ';
    text+='Future peak temporary storage has not been forecast. These planning scenarios are not a guaranteed upper bound. '+candidateRunDefaults();
    target.textContent=text;
  }catch(e){if(generation===candidateEstimateGeneration)target.textContent='Storage estimate unavailable: '+e.message+' Future peak temporary storage has not been forecast. '+candidateRunDefaults();}
  finally{if(generation===candidateEstimateGeneration)button.disabled=false;}
}
function candidateControls(){
  const running=['running','stop_requested'].includes(candidateJob?.status);
  const analyzing=candidateJob?.analysis?.status==='running'||candidateJob?.range_analysis?.status==='running';
  const reconstructing=['running','stop_requested'].includes(candidateReconstruction?.status)||['running','stop_requested'].includes(candidateJob?.reconstruction?.status);
  const selectedSource=candidateBaseMap(),reuseSelectedMap=$('gegi-candidate-selected-source').value==='map';
  $('gegi-candidate-start').disabled=candidateBusy||busy||trashBusy||active||running||reconstructing;
  $('gegi-candidate-stop').disabled=candidateBusy||candidateJob?.status!=='running';
  $('gegi-candidate-resume').disabled=candidateBusy||busy||trashBusy||active||reconstructing||!candidateJob?.resumable;
  $('gegi-candidate-refresh').disabled=candidateBusy||trashBusy;
  $('gegi-candidate-previous').disabled=candidateBusy||candidateOffset===0;
  $('gegi-candidate-next').disabled=candidateBusy||!candidatePage||candidateOffset+candidatePage.items.length>=candidatePage.total;
  $('gegi-candidate-analyze').disabled=candidateBusy||busy||trashBusy||active||analyzing||reconstructing||candidateJob?.status!=='completed'||!$('gegi-candidate-calibration').value;
  $('gegi-candidate-open-map').disabled=candidateBusy||!$('gegi-candidate-map').value;
  $('gegi-candidate-analyze-selected').disabled=candidateBusy||busy||trashBusy||active||analyzing||reconstructing||candidateJob?.status!=='completed'||!$('gegi-candidate-calibration').value||(reuseSelectedMap&&!selectedSource)||!$('gegi-candidate-selected-ids').value.trim();
  $('gegi-candidate-reconstruct-selected').disabled=candidateReconstructionBusy||candidateBusy||busy||trashBusy||active||analyzing||reconstructing||candidateJob?.status!=='completed'||!$('gegi-candidate-reconstruction-calibration').value||!$('gegi-candidate-selected-ids').value.trim();
  const group=candidateReconstructionGroup(),groupRunning=['running','stop_requested'].includes(group?.status);
  $('gegi-candidate-group-resume').hidden=!['stopped','interrupted','failed'].includes(group?.status);
  $('gegi-candidate-group-resume').disabled=candidateReconstructionBusy||candidateBusy||busy||trashBusy||active||analyzing||reconstructing;
  $('gegi-candidate-group-stop').hidden=!groupRunning;
  $('gegi-candidate-group-stop').disabled=candidateReconstructionBusy||!groupRunning||group?.stop_requested===true||group?.status==='stop_requested';
  $('gegi-candidate-group-direction').disabled=candidateReconstructionBusy||group?.status!=='completed';
  $('gegi-candidate-group-study').disabled=candidateReconstructionBusy||sourceStudyBusy||group?.status!=='completed';
  $('gegi-candidate-delete').disabled=!canDeleteRun(candidateJob);
  $('gegi-candidate-delete').title=candidateJob?.delete_reason||'Move this acquisition to the recycle bin. It can be restored.';
  $('gegi-candidate-register').disabled=candidateBusy||candidateReconstructionBusy||busy||trashBusy||active||running||analyzing||reconstructing;
  $('gegi-candidate-reconstruct').disabled=candidateReconstructionBusy||candidateBusy||busy||trashBusy||active||analyzing||reconstructing||candidateJob?.status!=='completed'||!$('gegi-candidate-reconstruction-calibration').value||!$('gegi-candidate-reconstruction-trigger').value.trim();
  $('gegi-candidate-reconstruct').textContent=['stopped','interrupted','failed'].includes(candidateReconstruction?.status)?'Resume reconstruction':'Reconstruct interactions';
  $('gegi-candidate-reconstruction-stop').hidden=!reconstructing;
  $('gegi-candidate-reconstruction-stop').disabled=candidateReconstructionBusy||!reconstructing||candidateReconstruction?.status==='stop_requested'||candidateReconstruction?.stop_requested===true||group?.stop_requested===true;
  candidateRangeRefresh?.(candidateJob);
}
function showCandidateOptions(reply){
    candidateCalibrationOptions={centers:reply.calibrations||[],interactions:reply.reconstruction_calibrations||[]};
    const prior=$('gegi-candidate-job').value;
    options('gegi-candidate-job',[{id:'',label:'Choose an acquisition'},...reply.jobs.map(job=>({id:job.name,label:job.name+' · '+job.status}))]);
    if(reply.jobs.some(job=>job.name===prior))$('gegi-candidate-job').value=prior;
    const calibration=$('gegi-candidate-calibration').value;
    options('gegi-candidate-calibration',[{id:'',label:'Choose an imported calibration'},...(reply.calibrations||[])]);
    if((reply.calibrations||[]).some(row=>row.id===calibration))$('gegi-candidate-calibration').value=calibration;
    else if(reply.calibrations?.length)$('gegi-candidate-calibration').value=reply.calibrations[0].id;
    const lateral=$('gegi-candidate-lateral-calibration').value,lateralOptions=(reply.lateral_calibrations||[])
      .map(row=>({...row,label:'Lateral where calibrated · '+row.label}));
    options('gegi-candidate-lateral-calibration',[{id:'',label:'Center templates'},...lateralOptions]);
    $('gegi-candidate-lateral-calibration').value=lateralOptions.some(row=>row.id===lateral)?lateral:'';
    const reconstructionCalibration=$('gegi-candidate-reconstruction-calibration').value;
    options('gegi-candidate-reconstruction-calibration',[{id:'',label:'Choose an imported interaction calibration'},...(reply.reconstruction_calibrations||[])]);
    $('gegi-candidate-reconstruction-calibration').value=(reply.reconstruction_calibrations||[]).some(row=>row.id===reconstructionCalibration)?reconstructionCalibration:reply.reconstruction_calibrations?.[0]?.id||'';
    candidateStatus(reply.jobs.length+' saved acquisitions. Select one to inspect its statistics and candidates.');
}
async function refreshCandidateRuns(){
  if(trashBusy)return;
  const generation=++candidateOptionsGeneration;
  candidateBusy=true;candidateControls();
  try{const reply=await api('/api/workflow/gegi-candidates/options');if(generation===candidateOptionsGeneration)showCandidateOptions(reply);}
  catch(e){candidateStatus(e.message,true);}finally{if(generation===candidateOptionsGeneration){candidateBusy=false;candidateControls();}}
}
function clearCandidateSelection(){
  ++candidateGeneration;++candidateEventGeneration;++candidatePlaneGeneration;
  candidateJob=null;candidatePage=null;candidateOffset=0;candidateRangeRefresh=null;
  showCandidateReconstructionGroup();
  candidateSelectedAnalysis=null;
  $('gegi-candidate-selected-source').value='interactions';
  $('gegi-candidate-selected-ids').value='';$('gegi-candidate-selected-status').textContent='Enter original trigger IDs to combine their saved interaction results.';
  resetCandidateReconstruction();$('gegi-candidate-reconstruction-trigger').value='';
  $('gegi-candidate-view').hidden=true;$('gegi-candidate-imaging').hidden=true;
  for(const id of ['gegi-candidate-map-view','gegi-candidate-summary','gegi-candidate-features','gegi-candidate-plots'])$(id).replaceChildren();
  for(const id of ['gegi-candidate-map','gegi-candidate-trigger','gegi-candidate-contact'])options(id,[]);
  $('gegi-candidate-receipt').textContent='No acquisition selected.';
  $('gegi-candidate-record').textContent='';candidateControls();sourceStudyContext();
}
function showCandidateJob(job){
  const changed=candidateJob?.name!==job.name||candidateJob?.report_sha256!==job.report_sha256;
  candidateJob=job;sourceStudyContext();const report=job.result,summary=$('gegi-candidate-summary');summary.replaceChildren();
  $('gegi-candidate-imaging').hidden=!report;
  if(changed){++candidatePlaneGeneration;$('gegi-candidate-map-view').replaceChildren();resetCandidateReconstruction();$('gegi-candidate-selected-source').value='interactions';}
  const savedGroup=candidateReconstructionGroup();
  if(changed&&savedGroup){
    $('gegi-candidate-selected-ids').value=savedGroup.selected_original_trigger_ids.join(', ');
    if(candidateCalibrationOptions.interactions.some(row=>row.id===savedGroup.calibration_id))$('gegi-candidate-reconstruction-calibration').value=savedGroup.calibration_id;
    $('gegi-candidate-selected-ids').closest('details').open=true;
  }
  showCandidateReconstructionGroup();
  const priorMap=$('gegi-candidate-map').value,maps=job.analysis_maps||[];
  options('gegi-candidate-map',[{id:'',label:'Choose a saved map'},...maps.map(row=>({id:row.analysis_id,
    label:(row.scope==='all_two_strip_candidates'?'All 2×2 candidates':row.scope==='explicit_selected_candidates'?'Selected original candidates · IDs '+row.selected_original_trigger_ids.join(', '):'Selected 2×2 candidates')+' · z = '+row.z_mm+' mm · '+row.plane_prior+
      (row.include_shared_strip?' · shared-strip map'+(Number.isInteger(row.shared_analyzed)?' · '+row.shared_analyzed+'/'+row.shared_total+' analyzed':''):'')+
      (row.position_model==='lateral'?' · Lateral where calibrated':'')+
      (row.compatibility?' · All-electrode fit residuals':'')}))]);
  $('gegi-candidate-map').value=maps.some(row=>row.analysis_id===priorMap)?priorMap:maps[0]?.analysis_id||'';
  const analysis=job.analysis;
  $('gegi-candidate-analysis-status').textContent=analysis?.status==='running'?'Analyzing saved candidates in the installed transport environment…':
    analysis?.status==='failed'?'Analysis failed: '+analysis.error:maps.length?'Saved maps are available. Opening a map does not repeat the fit.':
    'Choose the separate matching calibration and plane settings, then analyze all two-strip candidates.';
  if(candidateSelectedAnalysis?.name===job.name&&candidateSelectedAnalysis.report_sha256===job.report_sha256&&analysis?.analysis_id===candidateSelectedAnalysis.analysis_id){
    if(analysis.status==='completed'){$('gegi-candidate-map').value=analysis.analysis_id;candidateSelectedAnalysis=null;void openCandidatePlane();}
    else if(analysis.status==='failed'){$('gegi-candidate-selected-status').textContent='Selected map failed: '+analysis.error;candidateSelectedAnalysis=null;}
  }
  const entry=Array.from($('gegi-candidate-job').children).find(option=>option.value===job.name);
  if(entry)entry.textContent=job.name+' · '+job.status.replaceAll('_',' ');
  candidateStatus(job.name+' · '+job.status.replaceAll('_',' ')+(job.error?' · '+job.error:'')+
    (job.status==='running'&&job.progress?' · '+(job.progress.stage||job.progress.status||'processing'):'')+
    (job.status==='stop_requested'?' · Saving progress before stopping.':'')+
    (job.status==='stopped'?' · Saved. Resume continues with the original sources and acquisition clock.':''),job.status==='failed');
  $('gegi-candidate-receipt').textContent=JSON.stringify(report||job,null,2);
  if(!report){
    const progress=job.progress||{},duration=job.duration_s??progress.duration_s;
    if(Number.isFinite(progress.acquisition_time_ns)){
      const seconds=progress.acquisition_time_ns/1e9;
      summary.append(node('p','Physical acquisition time: '+metricValue(seconds)+(Number.isFinite(duration)?' / '+metricValue(duration):'')+' s.'));
      if(Number.isFinite(duration)&&duration>0){const bar=node('progress');bar.max=duration;bar.value=Math.max(0,Math.min(seconds,duration));bar.setAttribute('aria-label','Physical acquisition progress');summary.append(bar);}
    }
    const census=[['New parent decays',progress.new_parent_decays??progress.initial_parents],['Initial-daughter decays',progress.initial_daughter_decays]].filter(([,value])=>Number.isFinite(value));
    if(census.length)summary.append(node('p',census.map(([label,value])=>label+': '+value).join(' · '),'muted'));
  }
  if(report){
    const counts=report.storage_counts,metrics=node('div',undefined,'metrics');
    for(const [label,value]of [['Qualified triggers',report.counts.qualified_triggers],['Saved candidates',counts.saved_candidates],['Rejected rises',counts.rejected_rises],['Candidate store · bytes',report.artifacts['compton-candidates.sqlite'].bytes]]){
      const item=node('span',label);item.append(node('strong',String(value)));metrics.append(item);
    }
    summary.append(metrics,node('p',(report.identity?.scope?.includes('historical')?'Historical saved-library readout diagnostic. ':'')+
      'Acquisition '+metricValue(report.live_time_ns/1e9)+' s · all 34 channels processed; one all-electrode context saved per candidate.','muted'));
    const source=report.source||{},census=[['New parent decays',source.initial_parents],['Initial-daughter decays',source.initial_daughter_decays],['Transported roots',source.transport_primaries],['New parents without Ge deposits',source.zero_deposit_parents],['New parents with Ge deposits',source.nonzero_parents],['Initial daughters without Ge deposits',source.zero_deposit_initial_daughters],['Initial daughters with Ge deposits',source.nonzero_initial_daughters],['Native groups unavailable',source.unavailable_native_groups??source.native_unavailable_groups]].filter(([,value])=>value!==undefined);
    if(census.length)summary.append(node('p',census.map(([label,value])=>label+': '+value).join(' · '),'muted'));
    const initial=report.identity?.source_config?.initial_state;
    if(initial?.policy==='new_parent_decays_empty_daughters_at_start')summary.append(node('p','Startup source state: no pre-existing daughters at t = 0. Delayed deposit groups beyond this acquisition: '+(source.delayed_groups_after_acquisition===undefined?'not recorded':source.delayed_groups_after_acquisition)+'.','muted'));
    if(initial?.policy==='secular_equilibrium_poisson_daughters_v1')summary.append(node('p','Radioactive daughter populations use the source equilibrium model. Electronics start quiet with zero signal history.','muted'));
    const mean=initial?.initial_daughter_mean_population??source.initial_daughter_mean_population;
    if(Number.isFinite(mean))summary.append(node('p','Mean initial daughter population: '+metricValue(mean)+' (a statistical mean, separate from executed decay counts).','muted'));
    if(changed)void loadCandidatePage(0);
  }else if(changed){$('gegi-candidate-view').hidden=true;$('gegi-candidate-plots').replaceChildren();candidatePage=null;}
  candidateControls();
}
async function inspectCandidateJob(name,open=false){
  const generation=candidateGeneration;
  try{const job=await api('/api/workflow/gegi-candidates/state?'+new URLSearchParams({name}));
    if(generation===candidateGeneration&&$('gegi-candidate-job').value===name){showCandidateJob(job);if(open)openRunDetail('gegi');}
  }catch(e){if(generation===candidateGeneration)candidateStatus(e.message,true);}
}
async function startCandidateRun(){
  candidateBusy=true;candidateControls();
  try{
    const value=id=>{const text=$(id).value.trim();if(!text||!Number.isFinite(Number(text)))throw Error('Enter finite source activities and coordinates.');return Number(text);};
    const mode=$('gegi-candidate-mode').value,seed=exactInteger($('gegi-candidate-seed').value.trim(),'Seed');
    if(!['count','duration'].includes(mode))throw Error('Choose a startup count or physical acquisition duration.');
    const request={name:$('gegi-candidate-name').value.trim(),seed,
      activities_bq:['a','b'].map(source=>value('gegi-candidate-activity-'+source)),
      positions_mm:['a','b'].map(source=>['x','y','z'].map(axis=>value('gegi-candidate-'+source+'-'+axis)))};
    if(mode==='duration'){
      request.duration_s=value('gegi-candidate-duration');
      if(request.duration_s<=0)throw Error('Choose a finite positive physical acquisition duration in seconds.');
    }else{
      request.primary_count=exactInteger($('gegi-candidate-count').value.trim(),'New parent decays');
    }
    const driftCap=value('gegi-candidate-drift-cap'),nativeMethod=$('gegi-candidate-native-method').value;
    if(driftCap<=1)throw Error('Choose a drift support longer than the 1 ns integration step.');
    if(!['legacy','corrected'].includes(nativeMethod))throw Error('Select the native drift method.');
    if(driftCap!==1000)request.drift_cap_ns=driftCap;
    if(nativeMethod==='corrected')request.corrected_native=true;
    ++candidateGeneration;++candidateEventGeneration;
    const job=await api('/api/workflow/gegi-candidates/start',request),select=$('gegi-candidate-job');
    const entry=node('option',job.name+' · '+job.status);entry.value=job.name;select.append(entry);select.value=job.name;showCandidateJob(job);openRunDetail('gegi');
  }catch(e){candidateStatus(e.message,true);}finally{candidateBusy=false;candidateControls();}
}
async function manageCandidateRun(action){
  const job=candidateJob;
  if(!job)return;
  const generation=++candidateGeneration;++candidateEventGeneration;
  candidateBusy=true;candidateControls();
  try{
    const reply=await api('/api/workflow/gegi-candidates/'+action,{name:job.name});
    if(generation===candidateGeneration&&$('gegi-candidate-job').value===job.name)showCandidateJob(reply);
  }catch(e){if(generation===candidateGeneration)candidateStatus(e.message,true);}
  finally{candidateBusy=false;candidateControls();}
}
function selectedCandidateIds(){
  const text=$('gegi-candidate-selected-ids').value.trim();
  if(!text)throw Error('Enter original trigger IDs from this acquisition.');
  const ids=text.split(/[\s,]+/).map(value=>exactInteger(value,'Original trigger ID'));
  if(new Set(ids).size!==ids.length)throw Error('Enter each original trigger ID once.');
  return ids.sort((a,b)=>a-b);
}
function candidateReconstructionGroup(){
  const group=candidateJob?.reconstruction;
  return Array.isArray(group?.selected_original_trigger_ids)?group:null;
}
function showCandidateReconstructionGroup(){
  const group=candidateReconstructionGroup(),target=$('gegi-candidate-group-candidates');
  $('gegi-candidate-group').hidden=!group;target.replaceChildren();
  if(!group)return;
  const state=group.status==='running'&&group.stop_requested?'stop_requested':group.status;
  $('gegi-candidate-group-status').textContent='Original triggers '+group.selected_original_trigger_ids.join(', ')+' · '+state.replaceAll('_',' ')+
    (group.active_original_trigger_id!=null?' · active original trigger '+group.active_original_trigger_id:'')+(group.error?' · '+group.error:'');
  const table=node('table'),head=node('thead'),header=node('tr'),body=node('tbody');
  for(const text of ['Original trigger','Task status','Scientific status','']){const cell=node('th',text);cell.scope='col';header.append(cell);}
  head.append(header);table.append(head,body);
  for(const item of group.candidates||[]){
    const row=node('tr'),cell=node('td'),open=node('button','Open saved result');open.type='button';open.disabled=item.status!=='completed';
    open.onclick=async()=>{
      if(candidateReconstructionGroup()!==group)return;
      $('gegi-candidate-reconstruction-calibration').value=group.calibration_id;resetCandidateReconstruction();
      await openCandidateWaveforms(item);
    };
    cell.append(open);row.append(node('td',String(item.original_trigger_id)),node('td',item.status.replaceAll('_',' ')),
      node('td',item.fit_status?item.fit_status.replaceAll('_',' '):'Not available yet'),cell);body.append(row);
  }
  target.append(table);
}
async function reconstructSelectedCandidates(savedGroup=null){
  const job=candidateJob,generation=candidateGeneration;if(!job?.report_sha256)return;
  candidateReconstructionBusy=true;candidateControls();
  try{
    const trigger_ids=savedGroup?[...savedGroup.selected_original_trigger_ids]:selectedCandidateIds();
    const calibration_id=savedGroup?.calibration_id||$('gegi-candidate-reconstruction-calibration').value;
    if(!calibration_id)throw Error('Choose the matching interaction calibration below.');
    const reply=await api('/api/workflow/gegi-candidates/reconstruct-selected',{name:job.name,report_sha256:job.report_sha256,trigger_ids,calibration_id});
    if(generation!==candidateGeneration||candidateJob?.name!==job.name)return;
    candidateJob.reconstruction=reply;$('gegi-candidate-selected-ids').value=trigger_ids.join(', ');
    $('gegi-candidate-reconstruction-calibration').value=calibration_id;showCandidateReconstructionGroup();
    await inspectCandidateJob(job.name);
  }catch(error){if(generation===candidateGeneration)$('gegi-candidate-selected-status').textContent=error.message;}
  finally{candidateReconstructionBusy=false;candidateControls();}
}
function useCandidateGroupForDirection(){
  const group=candidateReconstructionGroup();if(group?.status!=='completed')return;
  const pair=candidateCalibrationOptions.interactions.find(row=>row.id===group.calibration_id);
  const center=candidateCalibrationOptions.centers.find(row=>row.ref===pair?.center_ref);
  $('gegi-candidate-selected-ids').value=group.selected_original_trigger_ids.join(', ');$('gegi-candidate-selected-source').value='interactions';
  $('gegi-candidate-calibration').value=center?.id||'';selectedCandidateStatus();
  $('gegi-candidate-selected-status').textContent=center?'Group IDs and matching center calibration are selected. Choose Build selected directional map to continue.':'Group IDs are selected. Import the matching center calibration to build the directional map.';
  $('gegi-candidate-selected-ids').scrollIntoView({behavior:'smooth'});
}
async function useCandidateGroupForStudy(){
  const job=candidateJob,group=candidateReconstructionGroup();if(group?.status!=='completed'||sourceStudyBusy)return;
  const pair=candidateCalibrationOptions.interactions.find(row=>row.id===group.calibration_id);
  openRunList();$('gegi-studies').open=true;await refreshSourceStudies();
  if(candidateJob?.name!==job.name||candidateJob?.report_sha256!==job.report_sha256)return;
  const acquisition=sourceStudyPreparation.acquisitions.find(row=>row.name===job.name&&row.report_sha256===job.report_sha256);
  const center=sourceStudyPreparation.calibrations.find(row=>row.ref===pair?.center_ref);
  if(!acquisition){sourceStudyStatus('The matching acquisition is not listed. Refresh studies to load this saved run.',true);return;}
  $('gegi-study-preparation-acquisition').value=acquisition.name;$('gegi-study-preparation-ids').value=group.selected_original_trigger_ids.join(', ');
  $('gegi-study-preparation-calibration').value=center?.id||'';showSourceStudyPreparationSelection();
  const input=$('gegi-study-preparation-ids');input.closest('details').open=true;input.scrollIntoView({behavior:'smooth'});input.focus();
}
function candidateBaseMap(){
  return (candidateJob?.analysis_maps||[]).find(row=>row.analysis_id===$('gegi-candidate-map').value&&
    ['all_two_strip_candidates','explicit_analysis_subset'].includes(row.scope));
}
function selectedCandidateStatus(){
  try{const ids=selectedCandidateIds(),reuseMap=$('gegi-candidate-selected-source').value==='map';
    if(reuseMap&&!candidateBaseMap())throw Error('Choose an original acquisition map above to reuse its fits, or choose Saved interaction results.');
    $('gegi-candidate-selected-status').textContent=ids.length+' original candidates selected. '+
      (reuseMap?'The chosen saved map supplies their existing fits.':'Using saved interaction results; unknown results remain unresolved.');}
  catch(error){$('gegi-candidate-selected-status').textContent=error.message;}
  candidateControls();
}
async function analyzeCandidateRun(selectedOnly=false){
  const job=candidateJob,generation=candidateGeneration;
  if(!job?.report_sha256)return;
  candidateBusy=true;candidateControls();
  try{
    const request={name:job.name,report_sha256:job.report_sha256,calibration_id:$('gegi-candidate-calibration').value,
      plane_prior:$('gegi-candidate-plane-prior').value};
    if(selectedOnly){
      const reuseMap=$('gegi-candidate-selected-source').value==='map',source=reuseMap?candidateBaseMap():null;
      if(reuseMap&&!source)throw Error('Choose an original acquisition map above to reuse its fits, or choose Saved interaction results.');
      request.selected_original_trigger_ids=selectedCandidateIds();
      request.source_analysis_id=source?.analysis_id||null;request.source_analysis_sha256=source?.analysis_sha256||null;
      $('gegi-candidate-selected-status').textContent='Building a directional compatibility map from '+request.selected_original_trigger_ids.length+' original candidates…';
    }
    if(!selectedOnly&&$('gegi-candidate-compatibility').checked)request.compatibility=true;
    if(!selectedOnly&&$('gegi-candidate-shared-strip').checked)request.include_shared_strip=true;
    const lateral=$('gegi-candidate-lateral-calibration').value;
    if(!selectedOnly&&lateral)request.lateral_calibration_id=lateral;
    for(const [key,id]of [['z_mm','z'],['extent_mm','extent'],['step_mm','step'],['sigma_deg','sigma']]){
      const text=$('gegi-candidate-plane-'+id).value.trim();request[key]=Number(text);
      if(!text||!Number.isFinite(request[key]))throw Error('Enter finite plane settings.');
    }
    const reply=await api('/api/workflow/gegi-candidates/analyze',request);
    if(generation!==candidateGeneration||candidateJob?.name!==job.name)return;
    if(selectedOnly&&!reply.reused)candidateSelectedAnalysis={name:job.name,report_sha256:job.report_sha256,analysis_id:reply.analysis_id};
    await inspectCandidateJob(job.name);
    if(reply.reused){$('gegi-candidate-map').value=reply.analysis_id;await openCandidatePlane();}
  }catch(error){if(generation===candidateGeneration)$(selectedOnly?'gegi-candidate-selected-status':'gegi-candidate-analysis-status').textContent=error.message;}
  finally{candidateBusy=false;candidateControls();}
}
async function openCandidatePlane(){
  const job=candidateJob,selected=(job?.analysis_maps||[]).find(row=>row.analysis_id===$('gegi-candidate-map').value);
  if(!selected)return;
  const generation=++candidatePlaneGeneration,target=$('gegi-candidate-map-view'),status=$('gegi-candidate-analysis-status');
  const current=()=>generation===candidatePlaneGeneration&&candidateJob?.name===job.name&&candidateJob?.report_sha256===job.report_sha256&&
    $('gegi-candidate-map').value===selected.analysis_id&&(candidateJob.analysis_maps||[]).some(row=>row.analysis_id===selected.analysis_id&&row.analysis_sha256===selected.analysis_sha256);
  candidateRangeRefresh=null;target.replaceChildren();status.textContent='Opening the saved source-plane map…';
  try{
    const reply=await api('/api/workflow/gegi-candidates/plane?'+new URLSearchParams({name:job.name,
      report_sha256:job.report_sha256,analysis_id:selected.analysis_id,analysis_sha256:selected.analysis_sha256}));
    if(!current())return;
    if(reply.name!==job.name||reply.report_sha256!==job.report_sha256||reply.analysis_id!==selected.analysis_id||
      reply.analysis_sha256!==selected.analysis_sha256||reply.kind!=='gegi_continuous_measured_plane_backprojection_v1')throw Error('Saved imaging and selected acquisition identities differ.');
    const {grid,layers,model,selection,candidate_analysis:analysis,shared_strip_plane:shared}=reply,selectedOnly=analysis.scope==='explicit_selected_candidates',partial=analysis.scope!=='all_two_strip_candidates';
    status.textContent=selectedOnly?'Selected analysis · '+analysis.selected_candidates+' original candidates · '+
      (analysis.source_mode==='sealed_interactions_only'?'saved interaction results.':'source map has '+analysis.source_two_strip_candidates+' two-strip candidates.'):
      (partial?'Partial analysis':'Full analysis')+' · '+analysis.selected_original_trigger_ids.length+' of '+analysis.two_strip_candidates+' two-strip candidates selected.';
    if(selectedOnly)$('gegi-candidate-selected-status').textContent='Opened saved directional map for original triggers '+analysis.selected_original_trigger_ids.join(', ')+'.';
    const population=selectedOnly?selection.source_population:selection;
    const source=analysis.source_census,nativeUnavailable=source.unavailable_native_groups??source.native_unavailable_groups??'not recorded in this saved result',layerChoice=node('select'),plot=node('div'),summary=node('p','','notice');
    const inspect=node('button','Inspect peak contributors'),contributors=node('div');
    const geometryNote=node('p',model.geometry+' '+model.ambiguity+' '+model.limits,'muted');
    const mapChoice=shared?node('select'):null, mapLabel=shared?node('label','Candidate groups'):null;
    let sharedDetails=null;
    let contributorGeneration=0;
    for(const key of Object.keys(layers)){const option=node('option',key==='all'?'All measured energies':key==='other_energy'?'Outside line windows':parseFloat(key)+' keV');option.value=key;layerChoice.append(option);}
    layerChoice.value='all';const label=node('label','Measured energy window');label.append(layerChoice);
    target.append(node('h4',selectedOnly?'Selected directional compatibility map':(partial?'Partial source-plane analysis':'Source-plane analysis')+' · directional compatibility'),
      ...(selectedOnly?[node('p',selection.selected_triggers+' selected original candidates. Each event contributes at most one nominal trigger unit; photon orders and integration nodes remain alternatives.')]:[]),
      node('p',(selectedOnly?'Source population: ':'')+population.qualified_triggers+' qualified triggers · '+population.qualified_energies+' measured energies · '+population.two_strip_triggers+' two-strip candidates. '+
        population.qualified_adc_live_time_ns/1e9+' of '+population.clock_live_time_ns/1e9+' s qualified after unknown-history exclusion.'),
      node('p','Original source census: '+source.initial_parents+' new parents · '+source.initial_daughter_decays+' initial-daughter decays. Native groups unavailable: '+nativeUnavailable+'.'),
      node('p','Assumed plane z = '+grid.assumed_z_mm+' mm; saved prior '+model.plane_prior+'. '+model.normalization),
      node('p','Directional compatibility is shown on the declared plane. Source probability and position uncertainty are uncalibrated.','muted'),
      ...(mapLabel?[mapLabel]:[]),label,summary,plot,inspect,contributors,
      geometryNote,
      featureDetails('Original IDs, full census and analysis provenance',{analysis_sha256:reply.analysis_sha256,input_sha256:reply.input_sha256,original_trigger_ids:reply.original_trigger_ids,candidate_analysis:analysis,
        ...(selectedOnly?{selection,event_contributions:reply.event_contributions}:{})}));
    if(selectedOnly)target.append(candidateEventContributionTable(reply.event_contributions,current));
    if(shared){
      for(const [value,text] of [['two-by-two','Two collecting strips on each face'],['shared','Shared strip on one face']]){
        const option=node('option',text);option.value=value;mapChoice.append(option);
      }
      mapChoice.value='two-by-two';
      mapLabel.append(mapChoice);
      sharedDetails=featureDetails('Shared-strip trigger IDs and fit counts',{original_trigger_ids:shared.original_trigger_ids,
        complete_population:shared.population,fit_status_counts:shared.fit_status_counts,
        omitted_original_trigger_count:shared.omitted_original_trigger_count});
      target.append(sharedDetails);
      mapChoice.onchange=paint;
    }
    if(analysis.position_model==='lateral'){
      const support=analysis.position_calibration_support_pair_counts,used=analysis.position_pair_counts;
      const fallback=Object.entries(analysis.position_fallback_counts).map(([reason,count])=>count+' '+lateralFallbackText(reason));
      status.textContent+=' Lateral positions requested.';
      target.append(node('p','Lateral calibration covers '+analysis.lateral_calibration.coverage_cells.length+' pixels. Across captured, energy-compatible pairs, ' +
        (support['2']||0)+' have two supported sites, '+(support['1']||0)+' have one, and '+(support['0']||0)+' have zero. Successful positions used '+
        (used.lateral||0)+' two-site lateral fits, '+(used.partial_lateral||0)+' one-site lateral fits, and '+(used.center||0)+' center fits.','notice'));
      if(fallback.length)target.append(node('p','Lateral fallback · '+fallback.join(' · '),'muted'));
    }
    const range=!partial||Array.isArray(reply.range_options)?candidateRangePanel(reply,current):null;
    if(range)target.append(range);
    function paint(){
      const showingShared=mapChoice?.value==='shared';
      const active=showingShared?shared:reply,layer=active.layers[layerChoice.value];
      ++contributorGeneration;contributors.replaceChildren();inspect.disabled=layer.projected_mass<=0||showingShared;
      inspect.hidden=showingShared;
      if(range)range.hidden=showingShared;
      if(sharedDetails)sharedDetails.hidden=!showingShared;
      geometryNote.textContent=active.model.geometry+' '+active.model.ambiguity+' '+active.model.limits;
      summary.textContent=layer.triggers+' triggers · '+layer.triggers_with_geometry+' with geometry · '+
        metricValue(layer.projected_mass)+' projected and '+metricValue(layer.unresolved_mass)+' unresolved nominal trigger units.';
      if(showingShared&&shared.omitted_original_trigger_count)summary.textContent+=' '+shared.omitted_original_trigger_count+' shared-strip triggers outside this analysis subset.';
      plot.replaceChildren(dualPlaneMap(grid,layer,false));
    }
    async function openContributors(offset=0){
      const layer=layerChoice.value,requestGeneration=++contributorGeneration,message=node('p','Reading saved pair fits and order contributions…','notice');
      const stillCurrent=()=>current()&&requestGeneration===contributorGeneration&&layerChoice.value===layer;
      message.setAttribute('role','status');contributors.replaceChildren(message);inspect.disabled=true;
      try{
        const result=await api('/api/workflow/gegi-candidates/contributors?'+new URLSearchParams({name:job.name,
          report_sha256:job.report_sha256,analysis_id:selected.analysis_id,analysis_sha256:selected.analysis_sha256,layer,offset:String(offset)}));
        if(!stillCurrent())return;
        if(result.name!==job.name||result.report_sha256!==job.report_sha256||result.analysis_id!==selected.analysis_id||
          result.analysis_sha256!==selected.analysis_sha256||result.layer!==layer||result.offset!==offset)throw Error('Peak contributions belong to a different saved map or energy window.');
        if(!result.peak){message.textContent='This layer has no projected contribution.';return;}
        message.textContent='Brightest cell ('+result.peak.position_mm.join(', ')+') mm'+(result.peak.on_image_edge?' · image edge':'')+
          ' · '+metricValue(result.peak.mass)+' nominal trigger units. Contributors '+(offset+1)+'–'+(offset+result.items.length)+' of '+result.total+'.';
        const list=node('ol');list.start=offset+1;
        for(const row of result.items){
          const trigger=node('li'),button=node('button','Open trigger '+row.original_trigger_id+' waveforms');
          button.onclick=()=>stillCurrent()?openCandidateWaveforms(row):undefined;
          trigger.append(node('strong','Trigger '+row.original_trigger_id+' · '+metricValue(row.energy_keV)+' keV · '+
            metricValue(100*row.peak_cell_share)+'% of peak cell'));
          for(const pair of row.pairings){
            const usedModel=pair.waveform_position_model;
            const waveform=pair.lateral_fit_diagnostics?.[usedModel]??pair.center_fit_diagnostics?.waveform;
            const cellText=pair.cells.map(cell=>'('+cell.join(', ')+')').join(' and ');
            const orders=pair.orders.map(order=>'order '+order.order.map(i=>i+1).join(' → ')+' · '+
              metricValue(100*order.peak_cell_mass/result.peak.mass)+'% of peak cell');
            const pairLabel=pair.node_index===undefined?'Pair '+pair.index:'Alternative '+(pair.alternative_index+1)+' · position sample '+(pair.node_index+1);
            trigger.append(node('p',pairLabel+' · electrodes '+cellText+' · '+
              (waveform?'waveform residual RMS '+metricValue(waveform.weighted_residual_rms)+' in noise-scale units':pair.waveform_fit_status.replaceAll('_',' '))+
              (orders.length?' · '+orders.join(' · '):''),'muted'));
            if(pair.lateral_calibration_support){
              const used={lateral:'Two-site lateral fit',partial_lateral:'One-site lateral fit',center:'Center fit'}[usedModel]||'Waveform position unavailable';
              const support=pair.lateral_calibration_support.map((supported,index)=>'site '+(index+1)+' '+(supported?'has a lateral grid':'has no lateral grid'));
              const fallback=pair.lateral_fallback_reason?' · '+lateralFallbackText(pair.lateral_fallback_reason):'';
              trigger.append(node('p',used+' · '+support.join(' · ')+fallback,'muted'));
            }
            if(waveform?.compatibility)trigger.append(candidateCompatibilityDetails(waveform));
          }
          trigger.append(featureDetails('Fit positions, order weights and original IDs',row),button);list.append(trigger);
        }
        const previous=node('button','Previous contributors'),next=node('button','Next contributors'),navigation=node('div',undefined,'actions');
        previous.disabled=offset===0;previous.onclick=()=>openContributors(Math.max(0,offset-result.page_size));
        next.disabled=offset+result.page_size>=result.total;next.onclick=()=>openContributors(offset+result.page_size);
        navigation.append(previous,next);contributors.append(list,navigation);
      }catch(error){if(stillCurrent())message.textContent=error.message;}
      finally{if(stillCurrent())inspect.disabled=false;}
    }
    inspect.onclick=()=>openContributors();
    layerChoice.onchange=paint;paint();
  }catch(error){if(current()){target.replaceChildren();status.textContent=error.message;}}
}
function candidateEventContributionTable(rows,current){
  const section=node('section'),table=node('table',undefined,'interaction-table'),head=node('thead'),labels=node('tr'),body=node('tbody');
  section.append(node('h4','Selected original event contributions'));
  for(const text of ['Original trigger','Measured energy · keV','Interaction method','Projected units','Unresolved units','']){const cell=node('th',text);cell.scope='col';labels.append(cell);}
  head.append(labels);table.append(head,body);
  for(const event of rows){
    const row=node('tr'),method=({saved_waveform_fit:'Saved waveform fit',native_refined:'Native refinement',blind_adc:'Measured ADC fit',unavailable:'Unavailable'}[event.reconstruction_method]||event.reconstruction_method.replaceAll('_',' '))+
      (event.fit_status&&event.fit_status!=='fitted'?' · '+event.fit_status.replaceAll('_',' '):'');
    for(const value of [event.original_trigger_id,event.energy_keV,method,event.projected_mass,event.unresolved_mass])row.append(node('td',interactionValue(value)));
    const cell=node('td'),open=node('button','Open trigger '+event.original_trigger_id+' waveforms');
    open.onclick=()=>current()?openCandidateWaveforms(event):undefined;cell.append(open);row.append(cell);body.append(row);
  }
  section.append(table);return section;
}
function candidateRangePanel(map,current){
  const common=map.candidate_analysis.scope==='explicit_selected_candidates';
  const region=node('section'),message=node('p','','notice'),output=node('div'),choices=node('select');
  const rangeOptions=new Map((map.range_options||[]).map(row=>[row.range_id,row]));
  const min=node('input'),max=node('input'),nuisance=node('input'),run=node('button','Run 3D range analysis'),open=node('button','Open saved range analysis');
  const binding={name:map.name,report_sha256:map.report_sha256,analysis_id:map.analysis_id,analysis_sha256:map.analysis_sha256};
  let loading=false,viewGeneration=0,lastStatus=null;
  message.setAttribute('role','status');message.setAttribute('aria-live','polite');
  for(const [input,value] of [[min,common?'1':'20'],[max,common?'4500':'10000']]){input.type='number';input.step='any';input.min='0';input.value=value;}
  nuisance.type='checkbox';nuisance.style.cssText='display:inline;width:auto;min-height:0;margin-right:8px';
  const fields=node('div',undefined,'horizontal');
  for(const [text,input] of [['Minimum search distance · mm',min],['Maximum search distance · mm',max]]){
    const label=node('label',text);label.append(input);fields.append(label);
  }
  const nuisanceLabel=node('label');nuisanceLabel.append(nuisance,node('span','Also fit the uniform-angle background fraction'));
  const saved=node('label','Saved 3D range results');saved.append(choices);
  const actions=node('div',undefined,'actions');actions.append(open,run);
  const hypothesis=node('select'),lines=node('input'),width=node('input');
  if(common){
    run.textContent='Find compatible distances';
    for(const [key,label] of [['measured_sum_absorption','Full absorption at measured energy sum'],['declared_line_escape','Two scatters followed by escape']]){
      const choice=node('option',label);choice.value=key;hypothesis.append(choice);
    }
    lines.placeholder='e.g. 1173.228, 1332.492';
    width.type='number';width.step='any';width.min='0';width.max='180';width.value=String(map.model.angular_nuisance_sigma_deg);
    const lineLabel=node('label','Allowed incident energies · keV, comma separated');lineLabel.append(lines);
    hypothesis.onchange=()=>{lineLabel.hidden=hypothesis.value!=='declared_line_escape';};hypothesis.onchange();
    for(const [label,input] of [['Interaction assumption',hypothesis],['Angular tolerance · degrees',width]]){
      const field=node('label',label);field.append(input);fields.append(field);
    }
    region.append(node('h4','Common-source distance for selected interactions'),
      node('p','Search all directions from the crystal centre, using the saved positions and both site orders. The angular tolerance is a geometric allowance. It has no calibrated confidence level.'),
      saved,fields,lineLabel,actions,message,output);
  }else{
    region.append(node('h4','Three-dimensional source range'),node('p','Fit directions on the full sphere and scan distance from detector origin (0, 0, 0) mm. The score profiles are uncalibrated.'),
      saved,fields,nuisanceLabel,actions,message,output);
  }
  function refreshChoices(){
    const selected=choices.value;
    choices.replaceChildren();
    for(const row of rangeOptions.values()){
      const text=(row.common_model?commonAssumption(row.common_model):row.file)+' · '+row.radial_search_mm.join('–')+' mm'+(row.profile_background?' · Profiled background':'')+
        (row.current_solver?'':' · Archived solver');
      const option=node('option',text);option.value=row.range_id;choices.append(option);
    }
    if(!rangeOptions.size){const option=node('option','No saved range results');option.value='';choices.append(option);}
    choices.value=rangeOptions.has(selected)?selected:rangeOptions.keys().next().value||'';
    open.disabled=!choices.value;
  }
  refreshChoices();
  async function openResult(entry){
    const generation=++viewGeneration;output.replaceChildren();message.textContent='Opening the saved range analysis…';
    try{
      const reply=await api('/api/workflow/gegi-candidates/range?'+new URLSearchParams({...binding,range_id:entry.range_id,range_sha256:entry.range_sha256}));
      if(!current()||generation!==viewGeneration)return;
      if(Object.keys(binding).some(key=>reply[key]!==binding[key])||reply.range_result.range_sha256!==entry.range_sha256||
        reply.range_result.range_id!==entry.range_id||reply.result.input_sha256!==map.analysis_sha256)throw Error('The range result belongs to a different saved map.');
      message.textContent=entry.current_solver?'Saved range analysis opened.':'Archived range analysis opened with its recorded solver version.';
      output.append(common?renderCommonRange(reply.result):renderCandidateRange(reply.result));
    }catch(error){if(current()&&generation===viewGeneration)message.textContent=error.message;}
  }
  choices.onchange=()=>{++viewGeneration;output.replaceChildren();open.disabled=!choices.value;};
  open.onclick=()=>openResult(rangeOptions.get(choices.value));
  run.onclick=async()=>{
    const low=Number(min.value),high=Number(max.value);
    if(!Number.isFinite(low)||!Number.isFinite(high)||low<=0||high<=low){message.textContent='Choose a positive increasing distance search.';return;}
    const options=common?{hypothesis:hypothesis.value,tolerance_deg:Number(width.value),
      incident_energies_keV:hypothesis.value==='declared_line_escape'?lines.value.split(',').map(Number):[]}:{profile_background:nuisance.checked===true};
    if(common&&(!(options.tolerance_deg>0&&options.tolerance_deg<=180)||options.incident_energies_keV.some(x=>!Number.isFinite(x)||x<=0))){
      message.textContent='Enter an angular tolerance above 0 and up to 180 degrees, and positive energies for escape.';return;
    }
    ++viewGeneration;output.replaceChildren();
    loading=true;run.disabled=true;message.textContent='Preparing range analysis from saved fits…';
    try{
      const reply=await api('/api/workflow/gegi-candidates/range',{...binding,radius_min_mm:low,radius_max_mm:high,...options});
      if(!current())return;
      if(reply.reused){rangeOptions.set(reply.range_id,reply);refreshChoices();choices.value=reply.range_id;await openResult(reply);}
      else await inspectCandidateJob(map.name);
    }catch(error){if(current())message.textContent=error.message;}
    finally{loading=false;candidateRangeRefresh?.(candidateJob);}
  };
  candidateRangeRefresh=job=>{
    if(!current())return;
    const range=job?.range_analysis;
    run.disabled=loading||busy||active||job?.analysis?.status==='running'||range?.status==='running';
    if(range?.analysis_sha256!==map.analysis_sha256||range.status===lastStatus)return;
    lastStatus=range.status;
    if(range.status==='running')message.textContent='Analyzing three-dimensional range from saved candidates…';
    if(range.status==='failed')message.textContent=range.error;
    if(range.status==='completed'&&range.range_result){
      const entry=range.range_result;
      rangeOptions.set(entry.range_id,entry);refreshChoices();choices.value=entry.range_id;
      message.textContent='Range analysis complete. Open the saved result.';
    }
  };
  candidateRangeRefresh(candidateJob);
  return region;
}
function commonAssumption(model){
  return (model.hypothesis==='declared_line_escape'?'Escape · '+model.incident_energies_keV.join(' / ')+' keV':'Measured-sum absorption')+
    ' · ±'+model.tolerance_deg+'°';
}
function renderCommonRange(result){
  const region=node('div'),g=result.geometry,table=node('table'),body=node('tbody'),head=node('thead'),labels=node('tr');
  const ids=list=>list.length?list.join(', '):'none';
  const state={compatible:'Compatible',excluded:'Excluded',undecided:'Undecided'};
  region.append(node('h5',commonAssumption(result.model)),
    node('p','Modeled triggers · '+ids(g.modeled_original_trigger_ids)+'. Missing geometry · '+ids(g.unknown_original_trigger_ids)+
      '. Partial geometry · '+ids(g.partially_unknown_original_trigger_ids)+'.'));
  if(g.full_group_status==='unavailable_missing_geometry')region.append(node('p','Full group unavailable. Distances refer only to the represented alternatives.','notice'));
  if(!g.bands.length){region.append(node('p','At least two events with measured geometry are needed.'));return region;}
  for(const label of ['Distance from centre (mm)','Common-source geometry'])labels.append(node('th',label));
  head.append(labels);table.append(head,body);
  for(const band of g.radial_summary){
    const row=node('tr');row.append(node('td',band.radial_mm.map(v=>Number(v.toPrecision(6))).join(' – ')),node('td',state[band.status]));body.append(row);
  }
  region.append(table,node('p','Far-field limit · '+state[g.far_field.status]+'. '+(g.far_field.status==='compatible'?
    'Distant sources remain possible under the angular constraint. ':'')+'The finite search ends at the chosen bounds or simulation boundary.'),
    node('p','Every compatible distance has a matching direction. Undecided bands may contain solutions. These ranges do not give a unique position or a confidence interval.','muted'),
    featureDetails('Example positions, matching orders and input details',{bands:g.bands,far_field:g.far_field,
      events:result.events,model:result.model,domain:result.domain,input_bindings:result.input_bindings,source_sha256:result.source_sha256}));
  return region;
}
function renderCandidateRange(result){
  const region=node('div'),view=node('div'),window=node('select'),label=node('label','Measured energy window');
  const names={'661.657_keV':'661.657 keV','1173.23_keV':'1173.23 keV','1332.49_keV':'1332.49 keV',cobalt_both_lines:'Co-60 line windows combined'};
  const fitNames={primary:'Fixed background',no_extra_background:'No extra background',first_clock_half:'First clock half',
    second_clock_half:'Second clock half',profiled_background:'Profiled background'};
  for(const key of Object.keys(result.fits)){const option=node('option',names[key]);option.value=key;window.append(option);}
  window.value='661.657_keV';label.append(window);region.append(label,view);
  const value=number=>Number.isFinite(number)?number.toFixed(2):'Unavailable';
  function paint(){
    const row=result.fits[window.value];view.replaceChildren();
    if(row.status!=='conditional_scores_computed'){
      view.append(node('p',row.selected_triggers+' measured triggers. At least one clock half has no usable cone geometry.','notice'));return;
    }
    const account=row.accounting,table=node('table'),body=node('tbody'),head=node('thead'),labels=node('tr');
    for(const text of ['Model','X, Y, Z (mm)','Center distance (mm)','Range score support','Gain over infinite distance']){
      const cell=node('th',text);cell.scope='col';labels.append(cell);
    }
    head.append(labels);table.append(head,body);
    for(const [key,fit] of Object.entries(row.fits)){
      const cells=node('tr'),profile=fit.profile_diagnostic;
      const status=profile.far_field_supported?'Infinite distance within score drop':profile.lower_open||profile.upper_open?
        'Open at search '+(profile.lower_open&&profile.upper_open?'bounds':profile.lower_open?'minimum':'maximum'):'Closed on sampled range';
      for(const text of [fitNames[key],fit.position_mm.map(value).join(', '),value(fit.center_distance_mm),status,value(fit.score_gain_over_far_field)])cells.append(node('td',text));
      body.append(cells);
    }
    const profiled=row.fits.profiled_background,primary=row.fits.primary,scroll=node('div',undefined,'dual-pixel-scroll');scroll.append(table);
    const profileDifference=profiled?' · Profiled versus fixed background '+value(Math.hypot(...profiled.position_mm.map((v,i)=>v-primary.position_mm[i])))+' mm.':'.';
    view.append(node('p',account.selected_triggers+' original triggers · '+account.triggers_with_geometry+' with geometry · '+
      account.allowed_saved_geometry_orders+' saved orders · '+value(account.projected_trigger_mass)+' projected and '+
      value(account.unresolved_trigger_mass)+' unresolved trigger units. Clock halves '+row.split_trigger_counts.join(' / ')+'.'),
      scroll,node('p','Position disagreement · Clock halves '+value(row.split_position_difference_mm)+' mm · Removing extra background '+
        value(row.background_position_difference_mm)+' mm'+profileDifference,'notice'),
      candidateRangePlot(row.fits,fitNames,result.model.radial_search_mm),
      featureDetails('Original selected trigger IDs and solver provenance',{selected_original_trigger_ids:row.selected_original_trigger_ids,
        source_sha256:result.source_sha256,input_bindings:result.input_bindings,software:result.software,model:result.model}));
  }
  window.onchange=paint;paint();return region;
}
function candidateRangePlot(fits,names,bounds){
  const wrapper=node('figure'),canvas=node('canvas'),caption=node('figcaption');
  canvas.width=680;canvas.height=250;canvas.style.maxWidth='100%';canvas.setAttribute('role','img');
  canvas.setAttribute('aria-label','Radial profile score loss versus center distance in millimeters on a logarithmic axis');
  const ctx=canvas.getContext('2d'),colors=['#12539c','#a12f26','#287444','#74429a','#8d5e0d'];
  const series=Object.entries(fits),drop=fits.primary.profile_diagnostic.score_drop;
  const x=distance=>54+(Math.log(distance/bounds[0])/Math.log(bounds[1]/bounds[0]))*595;
  const maxLoss=Math.max(drop*1.2,...series.flatMap(([,fit])=>fit.radial_profile.map(row=>row.loss_from_best_score)));
  const y=loss=>210-(Math.log1p(loss)/Math.log1p(maxLoss))*178;
  const line=(x0,y0,x1,y1)=>{ctx.beginPath();ctx.moveTo(x0,y0);ctx.lineTo(x1,y1);ctx.stroke();};
  ctx.strokeStyle='#657585';ctx.fillStyle='#354457';ctx.font='13px sans-serif';
  line(54,32,54,210);line(54,210,649,210);line(54,y(drop),649,y(drop));
  ctx.fillText('Score loss (log(1 + loss) scale)',8,20);
  for(const tick of [0,drop,10,50,maxLoss].filter((v,i,a)=>v<=maxLoss&&a.indexOf(v)===i)){
    ctx.fillText(tick===maxLoss?tick.toPrecision(3):String(tick),8,y(tick)+4);
  }
  ctx.fillText(String(bounds[0]),54,229);ctx.fillText(String(bounds[1]),610,229);ctx.fillText('Center distance (mm, log scale)',260,245);
  series.forEach(([key,fit],i)=>{
    const color=colors[i],profile=fit.radial_profile;ctx.strokeStyle=color;ctx.lineWidth=1.8;ctx.beginPath();
    profile.forEach((row,index)=>{const method=index?'lineTo':'moveTo';ctx[method](x(row.center_distance_mm),y(row.loss_from_best_score));});
    ctx.stroke();const legend=node('span',names[key]+(i===series.length-1?'':' · '));legend.style.color=color;caption.append(legend);
  });
  wrapper.append(canvas,caption,node('p','The line at score loss '+drop+' is a descriptive comparison threshold. Profiles and coordinate estimates are uncalibrated.','muted'));
  return wrapper;
}
function lateralFallbackText(reason){
  return {no_lateral_calibration_for_either_site:'without a lateral grid at either site',
    no_lateral_waveform_fit:'without a lateral waveform fit',
    lateral_optimizer_did_not_converge:'with a failed lateral optimizer'}[reason]||reason.replaceAll('_',' ');
}
function candidateCompatibilityDetails(fit){
  const details=node('details'),compatibility=fit.compatibility,table=node('table');
  details.append(node('summary','Residuals across all 34 electrodes'),
    node('p','ADC residuals are measured minus modeled after quiet-tail subtraction. The waveform fit used the marked electrodes.','muted'));
  const boundaries=Object.entries(fit.parameter_boundaries||{}).filter(([,value])=>value).map(([key,value])=>key+' '+value);
  if(boundaries.length)details.append(node('p','Fit parameters at a bound · '+boundaries.join(' · '),'muted'));
  const head=node('thead'),labels=node('tr'),body=node('tbody');
  for(const text of ['Electrode','Fit role','RMS (ADC codes)','Signed peak (ADC codes)','Peak time (ns)']){
    const cell=node('th',text);cell.scope='col';labels.append(cell);
  }
  head.append(labels);table.append(head,body);
  for(const [index,id] of compatibility.contact_ids.entries()){
    const row=node('tr');
    for(const value of [id,compatibility.fitted_contact_ids.includes(id)?'Fit electrode':'Other electrode',
      metricValue(compatibility.adc_rms_codes[index]),metricValue(compatibility.adc_peak_codes[index]),
      metricValue(compatibility.adc_peak_time_ns[index])])row.append(node('td',String(value)));
    body.append(row);
  }
  details.append(table);return details;
}
function resetCandidateReconstruction(){
  ++candidateReconstructionGeneration;candidateReconstruction=null;candidateReconstructionKey=null;candidateReconstructionBusy=false;
  $('gegi-candidate-reconstruction-result').replaceChildren();$('gegi-candidate-reconstruction-record').textContent='';
  $('gegi-candidate-reconstruction-status').textContent='Choose an original trigger and matching interaction calibration.';
}
function candidateReconstructionRequest(){
  if(!candidateJob?.report_sha256)return null;
  const calibration_id=$('gegi-candidate-reconstruction-calibration').value;
  if(!calibration_id)return null;
  const trigger_id=exactInteger($('gegi-candidate-reconstruction-trigger').value.trim(),'Original trigger ID');
  return {name:candidateJob.name,report_sha256:candidateJob.report_sha256,trigger_id,calibration_id};
}
function candidateReconstructionMatches(request,generation){
  return generation===candidateReconstructionGeneration&&candidateJob?.name===request.name&&candidateJob?.report_sha256===request.report_sha256&&
    $('gegi-candidate-reconstruction-calibration').value===request.calibration_id&&$('gegi-candidate-reconstruction-trigger').value.trim()===String(request.trigger_id);
}
function interactionValue(value){return Number.isFinite(value)?String(Number(value.toPrecision(7))):metricValue(value);}
function showCandidateReconstruction(reply,request){
  if(reply.name!==request.name||reply.report_sha256!==request.report_sha256||reply.original_trigger_id!==request.trigger_id||reply.calibration_id!==request.calibration_id)throw Error('Saved reconstruction and selected acquisition, original trigger or calibration identities differ.');
  candidateReconstruction=reply;
  const target=$('gegi-candidate-reconstruction-result'),status=$('gegi-candidate-reconstruction-status');target.replaceChildren();
  $('gegi-candidate-reconstruction-record').textContent=JSON.stringify(reply,null,2);
  const prefix='Original trigger '+request.trigger_id+' · ';
  if(reply.status!=='completed'){
    const state=reply.stop_requested?'stop_requested':reply.status;
    status.textContent=prefix+({not_started:'No saved interaction result. Reconstruct this trigger to save one.',running:'Reconstructing measured ADC; completed stages are saved.',stop_requested:'Stopping after the current stage; completed stages will be kept.',stopped:'Stopped with saved stages. Resume reconstruction to continue.',interrupted:'The previous session ended. Resume reconstruction from its saved stages.',failed:'Reconstruction failed; saved stages and failure details are retained.'}[state]||state.replaceAll('_',' '))+(reply.error?' '+reply.error:'');
    candidateControls();return;
  }
  const result=reply.result,fit=result.fit,observation=result.observation,interfaceCase=result.position_interface?.cases?.find(row=>row.original_trigger_id===request.trigger_id),state=interfaceCase?.position_fit_state||fit;
  const label={fitted:'Available local fit',ambiguous:'Ambiguous interaction fit',ambiguous_multimode:'Multiple interaction modes',not_retained_rejected_rise:'Rejected rise · no retained candidate ADC'}[result.status]||result.status.replaceAll('_',' ');
  status.textContent=prefix+label+(reply.reused?' · opened saved result':'');
  const metrics=node('div',undefined,'metrics');
  for(const [name,value]of [['Measured energy · keV',observation.measured_energy_keV],['Retained fit alternatives',fit.alternatives.length],['Electrode identities',observation.all_contact_ids?.length]]){const item=node('span',name);item.append(node('strong',metricValue(value)));metrics.append(item);}
  target.append(metrics);
  const method={native_refined:'Direct native refinement',blind_adc:'All-electrode measured ADC fit',unavailable:'Interaction estimate unavailable'}[result.method]||result.method;
  target.append(node('p',method+' · '+(state.point_estimate_status||fit.status).replaceAll('_',' ')));
  if(observation.adc_window_status)target.append(node('p','ADC window: '+observation.adc_window_status.replaceAll('_',' ')+'.','muted'));
  if(state.current_response_status)target.append(node('p','Response availability: '+state.current_response_status.replaceAll('_',' ')+'.','muted'));
  if(state.optimization_status)target.append(node('p','Optimizer: '+state.optimization_status.replaceAll('_',' ')+(state.stop_reason?' · '+state.stop_reason.replaceAll('_',' '):'')+'.','muted'));
  if(result.reason)target.append(node('p',result.reason,'muted'));
  for(const [index,alternative]of fit.alternatives.entries()){
    const table=node('table',undefined,'interaction-table'),head=node('thead'),header=node('tr'),body=node('tbody');
    for(const text of ['Site','X · mm','Y · mm','Z · mm','Energy · keV']){const cell=node('th',text);cell.scope='col';header.append(cell);}
    head.append(header);table.append(head,body);
    for(const [site,position]of alternative.positions_mm.entries()){
      const row=node('tr');for(const value of [site+1,...position,alternative.energies_keV[site]])row.append(node('td',interactionValue(value)));body.append(row);
    }
    target.append(node('h4','Alternative '+(index+1)+(Number.isFinite(alternative.weight)?' · relative fit weight '+metricValue(alternative.weight):'')),table,
      node('p','Common onset relative to trigger: '+interactionValue(alternative.onset_relative_to_trigger_ns)+' ns.','muted'));
    if(alternative.optimization_status&&alternative.optimization_status!==state.optimization_status)target.append(node('p','Alternative optimizer: '+alternative.optimization_status.replaceAll('_',' ')+'.','muted'));
    else if(!alternative.optimization_status&&typeof alternative.optimizer_success==='boolean')target.append(node('p','Alternative optimizer: '+(alternative.optimizer_success?'converged':'did not converge')+'.','muted'));
  }
  if(interfaceCase){
    const orders=(interfaceCase.orders||[]).map(order=>order.site_index_order.map(site=>site+1).join(' → '));
    if(orders.length)target.append(node('p','Retained photon orders: '+orders.join(' and ')+'.','muted'));
    if(interfaceCase.conditional_unknown_mass!==undefined)target.append(node('p','Position interface: represented mass '+metricValue(interfaceCase.conditional_represented_mass)+' · unresolved mass '+metricValue(interfaceCase.conditional_unknown_mass)+'.','muted'));
  }
  if(fit.alternatives.length)target.append(node('p','Position uncertainty is uncalibrated; retained local fits do not establish a unique source position.','muted'));
  candidateControls();
}
async function loadCandidateReconstruction(refresh=false){
  if(candidateReconstructionBusy&&refresh)return;
  let request;
  try{request=candidateReconstructionRequest();}catch(error){$('gegi-candidate-reconstruction-status').textContent=error.message;return;}
  if(!request)return;
  const key=JSON.stringify(request);if(!refresh&&key===candidateReconstructionKey)return;
  const generation=++candidateReconstructionGeneration;candidateReconstructionKey=key;
  $('gegi-candidate-reconstruction-result').replaceChildren();$('gegi-candidate-reconstruction-record').textContent='';
  $('gegi-candidate-reconstruction-status').textContent='Reading saved reconstruction for original trigger '+request.trigger_id+'…';
  try{const reply=await api('/api/workflow/gegi-candidates/reconstruction?'+new URLSearchParams(request));
    if(candidateReconstructionMatches(request,generation))showCandidateReconstruction(reply,request);
  }catch(error){if(candidateReconstructionMatches(request,generation)){$('gegi-candidate-reconstruction-status').textContent=error.message;candidateReconstructionKey=null;}}
}
async function reconstructCandidate(){
  let request,generation;
  try{
    request=candidateReconstructionRequest();if(!request)throw Error('Choose a completed acquisition and matching interaction calibration.');
    const trigger=$('gegi-candidate-trigger'),id=String(request.trigger_id);
    if(trigger.value!==id){
      if(!Array.from(trigger.children).some(option=>option.value===id)){const option=node('option','Trigger '+id+' · requested original ID');option.value=id;trigger.append(option);}
      trigger.value=id;void loadCandidateEvent();
    }
    generation=++candidateReconstructionGeneration;candidateReconstructionBusy=true;candidateControls();
    $('gegi-candidate-reconstruction-result').replaceChildren();$('gegi-candidate-reconstruction-record').textContent='';
    $('gegi-candidate-reconstruction-status').textContent='Starting measured-ADC reconstruction for original trigger '+id+'…';
    const reply=await api('/api/workflow/gegi-candidates/reconstruct',request);
    if(candidateReconstructionMatches(request,generation)){
      if(reply.status==='completed'&&!reply.result){const saved=await api('/api/workflow/gegi-candidates/reconstruction?'+new URLSearchParams(request));if(candidateReconstructionMatches(request,generation))showCandidateReconstruction(saved,request);}
      else showCandidateReconstruction(reply,request);
      await inspectCandidateJob(request.name);
    }
  }catch(error){if(!request||generation===undefined||candidateReconstructionMatches(request,generation))$('gegi-candidate-reconstruction-status').textContent=error.message;}
  finally{if(generation===candidateReconstructionGeneration){candidateReconstructionBusy=false;candidateControls();}}
}
async function stopCandidateReconstruction(){
  const group=candidateReconstructionGroup();
  if(['running','stop_requested'].includes(group?.status)){
    const job=candidateJob,generation=candidateGeneration;candidateReconstructionBusy=true;candidateControls();
    try{await api('/api/workflow/gegi-candidates/reconstruction-stop',{name:job.name});if(generation===candidateGeneration)await inspectCandidateJob(job.name);}
    catch(error){if(generation===candidateGeneration)$('gegi-candidate-group-status').textContent=error.message;}
    finally{candidateReconstructionBusy=false;candidateControls();}
    return;
  }
  const request=candidateReconstructionRequest(),generation=candidateReconstructionGeneration;if(!request)return;
  candidateReconstructionBusy=true;candidateControls();
  try{await api('/api/workflow/gegi-candidates/reconstruction-stop',{name:request.name});
    if(candidateReconstructionMatches(request,generation)){
      const saved=await api('/api/workflow/gegi-candidates/reconstruction?'+new URLSearchParams(request));
      if(candidateReconstructionMatches(request,generation))showCandidateReconstruction(saved,request);
      await inspectCandidateJob(request.name);
    }
  }catch(error){if(candidateReconstructionMatches(request,generation))$('gegi-candidate-reconstruction-status').textContent=error.message;}
  finally{candidateReconstructionBusy=false;candidateControls();}
}
async function registerCandidateRun(){
  candidateBusy=true;candidateControls();
  try{
    const request={name:$('gegi-candidate-import-name').value.trim(),run_ref:$('gegi-candidate-import-ref').value.trim()};
    if(!request.name||!request.run_ref)throw Error('Enter a name and the existing acquisition directory relative to this project.');
    const job=await api('/api/workflow/gegi-candidates/register',request);
    await refreshCandidateRuns();$('gegi-candidate-job').value=job.name;clearCandidateSelection();showCandidateJob(job);openRunDetail('gegi');
  }catch(error){$('gegi-candidate-import-status').textContent=error.message;}
  finally{candidateBusy=false;candidateControls();}
}
async function loadCandidatePage(offset){
  const job=candidateJob,generation=++candidateEventGeneration;
  if(!job?.report_sha256)return;
  candidateBusy=true;candidateControls();$('gegi-candidate-view').hidden=true;
  try{const reply=await api('/api/workflow/gegi-candidates/list?'+new URLSearchParams({name:job.name,report_sha256:job.report_sha256,offset:String(offset)}));
    if(job!==candidateJob||generation!==candidateEventGeneration)return;
    candidatePage=reply;candidateOffset=offset;
    options('gegi-candidate-trigger',reply.items.map(item=>({id:String(item.trigger_id),label:'Trigger '+item.trigger_id+' · '+metricValue(item.card.energy_keV)+' keV · '+item.reason.replaceAll('_',' ')})));
    candidateContactOptions();
    $('gegi-candidate-page').textContent=reply.total?'Candidates '+(offset+1)+'–'+(offset+reply.items.length)+' of '+reply.total:'No imaging candidates in this acquisition. The full statistics remain above.';
    $('gegi-candidate-view').hidden=false;
    $('gegi-candidate-trigger').disabled=$('gegi-candidate-contact').disabled=!reply.items.length;
    if(reply.items.length){const collecting=[...reply.items[0].card.x_collecting_strips,...reply.items[0].card.y_collecting_strips];if(collecting.length)$('gegi-candidate-contact').value=String(collecting[0]);void loadCandidateEvent();}
    else{$('gegi-candidate-features').replaceChildren();$('gegi-candidate-plots').replaceChildren();$('gegi-candidate-record').textContent='';$('gegi-candidate-event-status').textContent='No candidate waveform was saved.';}
  }catch(e){if(job===candidateJob)candidateStatus(e.message,true);}finally{candidateBusy=false;candidateControls();}
}
function candidateContactOptions(){
  options('gegi-candidate-contact',Array.from({length:34},(_,i)=>({id:String(i+1),label:'Electrode '+(i+1)+(i===16||i===33?' · guard':'')})));
}
async function openCandidateWaveforms(row){
  const trigger=$('gegi-candidate-trigger'),contact=$('gegi-candidate-contact'),view=$('gegi-candidate-view');
  const id=String(row.original_trigger_id);
  if(!Array.from(trigger.children).some(option=>option.value===id)){
    const option=node('option','Trigger '+id+(Number.isFinite(row.energy_keV)?' · '+metricValue(row.energy_keV)+' keV':''));option.value=id;trigger.append(option);
  }
  trigger.value=id;candidateContactOptions();
  contact.value=String(row.pairings?.find(pair=>pair.orders.some(order=>order.peak_cell_mass>0))?.cells[0][0]??1);
  trigger.disabled=contact.disabled=false;view.hidden=false;
  if(!candidatePage)$('gegi-candidate-page').textContent='Original trigger selected from the saved acquisition.';
  view.focus?.({preventScroll:true});view.scrollIntoView?.({behavior:'smooth'});
  await loadCandidateEvent();
}
async function loadCandidateEvent(){
  const job=candidateJob,trigger_id=$('gegi-candidate-trigger').value,contact_id=$('gegi-candidate-contact').value,generation=++candidateEventGeneration;
  if(!job?.report_sha256||!trigger_id||!contact_id)return;
  if($('gegi-candidate-reconstruction-trigger').value!==trigger_id){resetCandidateReconstruction();$('gegi-candidate-reconstruction-trigger').value=trigger_id;}
  void loadCandidateReconstruction();candidateControls();
  $('gegi-candidate-event-status').textContent='Reading original trigger '+trigger_id+' · electrode '+contact_id+'…';
  $('gegi-candidate-plots').replaceChildren();$('gegi-candidate-features').replaceChildren();
  $('gegi-candidate-record').textContent='';
  try{const reply=await api('/api/workflow/gegi-candidates/event?'+new URLSearchParams({name:job.name,report_sha256:job.report_sha256,trigger_id,contact_id}));
    if(job!==candidateJob||generation!==candidateEventGeneration||String(reply.trigger_id)!==trigger_id||String(reply.contact_id)!==contact_id)return;
    const channel=reply.channel,metrics=node('div',undefined,'metrics');
    for(const [label,key]of [['Fast area · keV-equivalent','fast_signal_keV_equiv'],['Slow energy · keV','slow_energy_keV'],['Preamp CFD50 · ns','preamp_cfd50_ns']]){const item=node('span',label);item.append(node('strong',metricValue(channel[key])));metrics.append(item);}
    $('gegi-candidate-features').append(metrics,node('p','Channel flags: '+(channel.flags.join(', ')||'none')+'. Fast area: 0–240 ns; slow energy: 880–980 ns.','muted'));
    $('gegi-candidate-event-status').textContent='Original trigger '+trigger_id+' · electrode '+contact_id+' · '+reply.trace.time_ns.length+' saved ADC samples at '+reply.sample_period_ns+' ns intervals.';
    for(const [key,label,unit]of [['preamp_V','Preamplifier ADC','V'],['fast_V','Fast filter','V'],['slow_keV','Slow filter','keV']])$('gegi-candidate-plots').append(gegiTracePlot(reply.trace,key,label,unit,{digital:true,triggerRelative:true,sampleCaption:reply.filter_scope}));
    $('gegi-candidate-record').textContent=JSON.stringify({trigger_id:reply.trigger_id,card:reply.card,identities:reply.identities,channel:reply.channel,event_flags:reply.event_flags},null,2);
  }catch(e){if(job===candidateJob&&generation===candidateEventGeneration)$('gegi-candidate-event-status').textContent=e.message;}
}
function openSourceStudies(){openRunList();if($('gegi-studies').open)void refreshSourceStudies();else $('gegi-studies').open=true;$('gegi-studies').focus();$('gegi-studies').scrollIntoView({behavior:'smooth'});}
$('gegi-studies').ontoggle=()=>{if($('gegi-studies').open&&!sourceStudyBusy)void refreshSourceStudies();};
$('gegi-study-from-candidates').onclick=openSourceStudies;
$('gegi-observations').ontoggle=async()=>{
  if(!$('gegi-observations').open||observationBusy)return;
  observationBusy=true;observationControls();
  try{await observationInventory($('gegi-observation-list').value);}
  catch(error){$('gegi-observation-status').textContent=error.message;}
  finally{observationBusy=false;observationControls();}
};
function selectObservation(upload){
  if(upload)$('gegi-observation-list').value='';
  else $('gegi-observation-file').value='';
  $('gegi-observation-report').replaceChildren();
  $('gegi-observation-status').textContent=upload?($('gegi-observation-file').files.length?'Use Analyze observation to process the selected file.':'Choose the matching observation JSON file.'):
    ($('gegi-observation-method').value==='mixed'&&patternSources.has($('gegi-observation-list').value)?
      'Open the saved result or choose an activity analysis to reuse its measured cards.':
      'Use Open saved result to view the selected analysis.');
  observationControls();
}
$('gegi-observation-file').onchange=()=>selectObservation(true);
$('gegi-held-out').ontoggle=observationComparisons;
$('gegi-observation-method').onchange=()=>selectObservation(!$('gegi-observation-list').value);
$('gegi-pattern-action').onchange=()=>selectObservation(!$('gegi-observation-list').value);
$('gegi-observation-list').onchange=()=>selectObservation(false);
$('gegi-observation-analyze').onclick=()=>openObservation(true);
$('gegi-observation-reopen').onclick=()=>openObservation(false);
$('gegi-pattern-export').onclick=exportObservationPatterns;
$('gegi-study-refresh').onclick=refreshSourceStudies;
$('gegi-study-register').onclick=()=>registerSourceStudy();
$('gegi-study-holdout').onclick=()=>registerSourceStudy(true);
$('gegi-study-configuration-name').oninput=sourceStudyControls;
$('gegi-study-configuration-acquisition').onchange=sourceStudyPreparedInputs;
$('gegi-study-prepared-input').onchange=showSourceStudyPreparedInput;
$('gegi-study-configure').onclick=configureSourceStudy;
$('gegi-study-preparation-acquisition').onchange=()=>{$('gegi-study-preparation-ids').value='';showSourceStudyPreparationSelection();};
$('gegi-study-model-profile').onchange=$('gegi-study-preparation-calibration').onchange=showSourceStudyPreparationSelection;
$('gegi-study-preparation-ids').oninput=showSourceStudyPreparationSelection;
$('gegi-study-use-original-ids').onclick=()=>{const acquisition=selectedSourceStudyPreparationAcquisition();if(acquisition){$('gegi-study-preparation-ids').value=acquisition.original_trigger_ids.join(', ');showSourceStudyPreparationSelection();}};
for(const id of ['gegi-study-preparation-name','gegi-study-samples-per-stratum','gegi-study-seed-base','gegi-study-noise-draws','gegi-study-energy-steps'])$(id).oninput=sourceStudyControls;
$('gegi-study-add-source-point').onclick=addSourceStudyPoint;
addSourceStudyPoint();
$('gegi-study-prepare').onclick=prepareSourceStudy;
$('gegi-study-model-bundle').oninput=sourceStudyControls;
$('gegi-study-import-model').onclick=importSourceStudyModel;
for(const id of ['gegi-study-mixture-name','gegi-study-mixture-weight-cs','gegi-study-mixture-weight-co1','gegi-study-mixture-weight-co2'])$(id).oninput=sourceStudyControls;
$('gegi-study-mixture-cs').onchange=$('gegi-study-mixture-co').onchange=sourceStudyControls;
$('gegi-study-compose-model').onclick=composeSourceStudyModel;
$('gegi-study-spatial-mixture-name').oninput=sourceStudyControls;
$('gegi-study-mix-saved').onclick=mixSavedSourceStudy;
$('gegi-study-independent-name').oninput=sourceStudyControls;
$('gegi-study-independent-model').onchange=sourceStudyControls;
$('gegi-study-independent-save').onclick=independentSavedSourceStudy;
for(const id of ['gegi-study-fraction-name','gegi-study-fraction-grid'])$(id).oninput=sourceStudyControls;
$('gegi-study-fraction-first').onchange=$('gegi-study-fraction-second').onchange=sourceStudyControls;
$('gegi-study-fraction-save').onclick=profileSourceStudyFractions;
$('gegi-study-background-name').oninput=sourceStudyControls;
$('gegi-study-background-refresh').onclick=loadSourceStudyBackgroundCases;
$('gegi-study-background-save').onclick=saveSourceStudyBackgroundMixture;
$('gegi-study-parent-source-name').oninput=sourceStudyControls;
$('gegi-study-parent-source-refresh').onclick=loadSourceStudyParentSources;
$('gegi-study-parent-source-save').onclick=saveSourceStudyParentMixture;
$('gegi-study-name').onchange=()=>{
  ++sourceStudyGeneration;sourceStudy=null;$('gegi-study-results').replaceChildren();$('gegi-study-stages').replaceChildren();sourceStudyControls();
  const name=$('gegi-study-name').value;if(name)void inspectSourceStudy(name);else sourceStudyStatus('Choose a saved study or create a study above.');
};
$('gegi-study-list').onchange=renderSourceStudyList;
$('gegi-study-source-model').onchange=sourceStudyModelDescription;
$('gegi-study-register-name').oninput=$('gegi-study-manifest').oninput=sourceStudyControls;
$('gegi-study-start').onclick=()=>manageSourceStudy('start');
$('gegi-study-stop').onclick=()=>manageSourceStudy('stop');
$('gegi-study-resume').onclick=()=>manageSourceStudy('resume');
$('gegi-study-open').onclick=openSourceStudyResults;
$('gegi-study-archive').onclick=()=>manageSourceStudy('archive');
$('gegi-study-restore').onclick=()=>manageSourceStudy('restore');
$('gegi-study-acquisition').onclick=()=>{showPage('new');showTask('gegi');$('gegi-candidate-panel').scrollIntoView({behavior:'smooth'});};
sourceStudyControls();
$('gegi-candidate-refresh').onclick=refreshCandidateRuns;
$('gegi-candidate-register').onclick=registerCandidateRun;
$('gegi-candidate-reconstruct').onclick=reconstructCandidate;
$('gegi-candidate-reconstruct-selected').onclick=()=>reconstructSelectedCandidates();
$('gegi-candidate-group-resume').onclick=()=>reconstructSelectedCandidates(candidateReconstructionGroup());
$('gegi-candidate-group-stop').onclick=stopCandidateReconstruction;
$('gegi-candidate-group-direction').onclick=useCandidateGroupForDirection;
$('gegi-candidate-group-study').onclick=useCandidateGroupForStudy;
$('gegi-candidate-reconstruction-stop').onclick=stopCandidateReconstruction;
$('gegi-candidate-reconstruction-calibration').onchange=()=>{resetCandidateReconstruction();candidateControls();void loadCandidateReconstruction();};
$('gegi-candidate-reconstruction-trigger').oninput=()=>{resetCandidateReconstruction();candidateControls();};
$('gegi-candidate-start').onclick=startCandidateRun;
$('gegi-candidate-stop').onclick=()=>manageCandidateRun('stop');
$('gegi-candidate-resume').onclick=()=>manageCandidateRun('resume');
$('gegi-candidate-delete').onclick=()=>deleteStoredRun('candidate',candidateJob);
$('gegi-candidate-mode').onchange=candidateModeFields;
candidateModeFields();
$('gegi-candidate-job').onchange=()=>{clearCandidateSelection();const name=$('gegi-candidate-job').value;if(name)void inspectCandidateJob(name,true);else candidateStatus('Choose a saved acquisition.');};
$('gegi-candidate-trigger').onchange=$('gegi-candidate-contact').onchange=loadCandidateEvent;
$('gegi-candidate-previous').onclick=()=>loadCandidatePage(Math.max(0,candidateOffset-100));
$('gegi-candidate-next').onclick=()=>loadCandidatePage(candidateOffset+100);
$('gegi-candidate-estimate').onclick=estimateCandidateStorage;
$('gegi-candidate-analyze').onclick=()=>analyzeCandidateRun();
$('gegi-candidate-analyze-selected').onclick=()=>analyzeCandidateRun(true);
$('gegi-candidate-selected-ids').oninput=selectedCandidateStatus;
$('gegi-candidate-selected-source').onchange=selectedCandidateStatus;
$('gegi-candidate-open-map').onclick=openCandidatePlane;
$('gegi-candidate-calibration').onchange=candidateControls;
$('gegi-candidate-map').onchange=()=>{++candidatePlaneGeneration;$('gegi-candidate-map-view').replaceChildren();if($('gegi-candidate-selected-ids').value.trim())selectedCandidateStatus();else candidateControls();};
for(const id of ['gegi-candidate-estimate-count',...['a','b'].flatMap(source=>['gegi-candidate-activity-'+source,...['x','y','z'].map(axis=>'gegi-candidate-'+source+'-'+axis)])])$(id).addEventListener('input',invalidateCandidateEstimate);

function importedGeGIConfig(c,batched){
  const fields=['name','cryostat','detector','source','pose','primary_count','seed','threads','electronics','gamma_energy_keV','source_position_mm'];
  const detector=catalog.detectors.find(d=>d.id===c.detector),source=catalog.sources.find(s=>s.id===c.source);
  if(batched||Object.keys(c).sort().join()!==fields.sort().join()||c.cryostat!=='gegi_cryostat_v1'||c.detector!=='GeGI_3D'||c.source!=='gegi_mono_gamma_v1'||c.pose!=='custom'||!detector?.available||!detectorFits(detector,c.cryostat)||!source?.available||!detector.sources.includes(c.source)||!catalog.cryostats.some(x=>x.id===c.cryostat&&x.available)||!Number.isSafeInteger(c.primary_count)||c.primary_count<1||c.primary_count>10000||!Number.isInteger(c.seed)||c.seed<1||c.seed>2147483646||![1,2].includes(c.threads)||typeof c.name!=='string'||!Number.isFinite(c.gamma_energy_keV)||c.gamma_energy_keV<1||c.gamma_energy_keV>10000||!Array.isArray(c.source_position_mm)||c.source_position_mm.length!==3||!c.source_position_mm.every(Number.isFinite))throw Error('The imported GeGI setup is unavailable. No selection was replaced.');
  if(!c.electronics||Object.keys(c.electronics).sort().join()!==[...catalog.electronics_keys].sort().join())throw Error('Imported electronics fields do not match this application.');
  for(const key of catalog.electronics_keys){const value=c.electronics[key];if(key==='peak_policy'?typeof value!=='string':key.startsWith('peak_gate_')?value!==null&&!Number.isFinite(value):!Number.isFinite(value))throw Error('Imported electronics values have invalid types.');}
  if((c.electronics.peak_gate_start_ns===null)!==(c.electronics.peak_gate_end_ns===null))throw Error('A peak gate requires both boundaries.');
  return {...c,source_position_mm:[...c.source_position_mm],electronics:{...c.electronics}};
}
function resetGeGIResult(){gegiGeneration++;gegiEventGeneration++;gegiImagingGeneration++;if(gegiResult){gegiResult.event=null;gegiResult.imaging=null;}resetGeGIDigital();gegiResult=null;gegiJourney?.destroy?.();gegiJourney=null;$('gegi-result').hidden=true;$('gegi-plots').replaceChildren();$('gegi-journey').replaceChildren();$('gegi-digital-panel').open=false;$('gegi-imaging-panel').open=false;$('gegi-imaging').replaceChildren();$('gegi-imaging-status').textContent='';$('gegi-cones').textContent='';$('gegi-event-record').textContent='';$('gegi-truth-record').textContent='';$('gegi-event-filter').textContent='';$('gegi-event-files').replaceChildren();}
function gegiIdentity(reply,job,derivative=null){
  if(reply?.kind!=='gegi_multichannel_summary_v1'||reply.name!==job.name||reply.configuration_sha256!==job.configuration_sha256||reply.saved_derivative_name!==derivative||typeof reply.results_sha256!=='string'||!/^[a-f0-9]{64}$/.test(reply.results_sha256)||!reply.counts||reply.counts.initial_primaries!==job.selection.primary_count||!Array.isArray(reply.channels)||reply.channels.length!==34||!Array.isArray(reply.event_index)||typeof reply.imaging_available!=='boolean'||Object.hasOwn(reply,'events')||Object.hasOwn(reply,'imaging'))throw Error('Saved GeGI summary and selected run identities differ.');
  const ids=reply.event_index.map(e=>e.event_id);if(ids.some(id=>!Number.isSafeInteger(id)||id<0)||new Set(ids).size!==ids.length||reply.event_index.some(e=>!Number.isFinite(e.truth_edep_keV)||e.truth_edep_keV<=0||Object.keys(e).some(key=>!['event_id','status','truth_edep_keV'].includes(key))))throw Error('Saved GeGI nonzero event census is invalid.');
  if(reply.counts.nonzero_primaries!==undefined&&reply.counts.nonzero_primaries!==ids.length)throw Error('Saved GeGI event count differs from its complete census.');
  if(reply.channels.some((c,i)=>c.id!==i+1)||reply.counts.zero_deposit_primaries+ids.length!==reply.counts.initial_primaries)throw Error('Saved GeGI electrode identities or initial census changed.');
  return reply;
}
function gegiPartIdentity(reply,context,kind){
  const data=context.data;
  if(reply?.kind!==kind||reply.name!==data.name||reply.configuration_sha256!==data.configuration_sha256||reply.saved_derivative_name!==data.saved_derivative_name||reply.results_sha256!==data.results_sha256)throw Error('Saved GeGI response differs from the opened run, derivative or sealed result. Reopen the results.');
  return reply;
}
function gegiPartQuery(context,extra={}){
  return new URLSearchParams({name:context.job.name,results_sha256:context.data.results_sha256,...(context.data.saved_derivative_name?{derivative:context.data.saved_derivative_name}:{}),...extra});
}
function gegiEventIdentity(reply,context,id){
  gegiPartIdentity(reply,context,'gegi_multichannel_event_v1');const event=reply.event,index=context.data.event_index.find(e=>e.event_id===id);
  if(reply.event_id!==id||!event||event.event_id!==id||!index||event.status!==index.status||event.truth_edep_keV!==index.truth_edep_keV||!(Array.isArray(event.channels)&&event.channels.length===34&&event.channels.every((c,i)=>c.contact_id===i+1)||event.channels===null&&event.status==='native_failed'))throw Error('Saved GeGI nonzero event census or channel identities differ from the selected event.');
  return event;
}
function gegiArtifactEntry(job,file,stamp=null){
  const row=node('div');row.append(action('Download '+file,()=>download(job.name,file)));
  row.append(node('small',stamp?stamp.bytes+' bytes · SHA256 '+stamp.sha256:'Exact saved run file; COMPLETE.json binds its saved identity.','muted'));return row;
}
function gegiSavedFiles(job){
  const target=$('gegi-files');target.replaceChildren(node('h3','Actual saved stage data'));
  target.append(node('p','These protected links retrieve original saved files. No simulation starts. Files remain in .local/runs/'+job.name+'/.','muted'));
  const settings=node('details');settings.append(node('summary','Settings, complete channel data and completion'));
  for(const file of ['resolved-config.json','run.json','COMPLETE.json','response/results.json'])settings.append(gegiArtifactEntry(job,file,file.startsWith('response/')?job.stages?.response?.artifacts?.[file.slice(9)]:null));
  settings.append(savedIdentity('Run configuration identity','SHA256 '+job.configuration_sha256+' · radiation seed '+job.selection.seed));target.append(settings);
  const stages=[['geometry','transport/','Geometry and source','Geometry, source coordinates, material assumptions and original commands.'],['radiation','transport/','Radiation transport','Original LH5 transport data; deposits and particle birth times are separate from carrier drift.'],['event_ledger','transport/stream/','Event ledger','Normalized nonzero deposits retain original primary IDs, row references and full-count denominators.'],['response','response/','Charge, readout and reconstruction','Independent timing/calibration, all-channel results and signal-derived candidate cones. Event-specific native files appear above.']];
  for(const [key,base,label,purpose]of stages){const entries=Object.entries(job.stages?.[key]?.artifacts||{}).filter(([ref])=>key!=='response'||!ref.startsWith('events/')&&ref!=='results.json');if(!entries.length)continue;const detail=node('details');detail.append(node('summary',label),node('p',purpose,'muted'));for(const [ref,stamp]of entries)detail.append(gegiArtifactEntry(job,base+ref,stamp));target.append(detail);}
}
function gegiEventFiles(context,event){
  const target=$('gegi-event-files');target.replaceChildren();if(!event)return;
  const original=context.job.stages?.response?.artifacts||{},prefix='events/'+event.event_id;
  for(const [ref,stamp]of Object.entries(original))if(ref===prefix+'.json'||ref===prefix+'.json.sha256'||ref===prefix+'-signals.csv')target.append(gegiArtifactEntry(context.job,'response/'+ref,stamp));
  if(!target.children.length)target.append(node('p','Use response/results.json in the saved stage files for this event’s retained channel and reconstruction records.','muted'));
}
function gegiSignalJourney(context,event){
  gegiJourney?.destroy?.();gegiJourney=null;const target=$('gegi-journey');target.replaceChildren();
  const shared=globalThis.GeGISignalJourney;$('gegi-plots').hidden=!!shared?.mount;$('gegi-channel-control').hidden=!!shared?.mount;
  if(!event||!shared?.mount)return;
  const representative={event_id:event.event_id,group_id:event.group_id??null,status:event.status,channels:event.channels,reconstruction:event.reconstruction??null,native_error:event.native_error??null,original_identity:{run_name:context.job.name,event_id:event.event_id,configuration_sha256:context.job.configuration_sha256},selection_rule:'Selected original nonzero primary ID; candidate display uses saved signal reconstruction.',channel_metadata:context.data.channels};
  const group={representative,initial_primary_denominator:context.data.counts.initial_primaries,counts:context.data.counts};
  gegiJourney=shared.mount(target,{groups:{'Selected saved event':group}},{scope:'student',selectedContactId:Number($('gegi-channel').value),onChannelChange:id=>{$('gegi-channel').value=String(id);showGeGIEvent(true);}});
}
async function openGeGIResult(job,savedSummary=null,derivative=null){
  $('run-stage-details').open=false;openRunDetail();
  const prior=gegiResult?.job.name===job.name?{event:$('gegi-event').value,channel:$('gegi-channel').value}:null;
  showRun(job);resetGeGIResult();const generation=gegiGeneration;resultGeneration++;plotGeneration++;result=null;resetResultOptions();$('result').hidden=true;
  let reply;try{reply=savedSummary??await api('/api/workflow/gegi-summary?'+new URLSearchParams({name:job.name,...(derivative?{derivative}:{})}));}catch(e){if(generation!==gegiGeneration||selectedJob!==job.name)return;throw e;}
  if(generation!==gegiGeneration||selectedJob!==job.name)return;
  const data=gegiIdentity(reply,job,derivative);
  gegiResult={job,data,event:null,imaging:null};$('gegi-result-heading').textContent=job.name+(data.saved_derivative_name?' · reconstruction '+data.saved_derivative_name:'')+' · '+savedSourceLabel(job.selection)+' · source detector xyz ['+job.selection.source_position_mm.join(', ')+'] mm';
  const c=data.counts;$('gegi-counts').textContent=c.initial_primaries+(job.selection.source==='gegi_mono_gamma_v1'?' initial gamma primaries':' initial isotope nuclei')+' · '+c.zero_deposit_primaries+' zero-deposit · '+data.event_index.length+' stored nonzero events · '+metricValue(c.native_failed_groups)+' native failures'+(c.accepted_nonzero_primaries!==undefined?' · '+c.accepted_nonzero_primaries+' readout accepted · '+c.rejected_nonzero_primaries+' readout rejected':'')+'. Initial primaries remain the efficiency denominator.';
  $('gegi-limitations').textContent=(data.reconstruction_algorithm?.kind==='gegi_standalone_saved_reconstruction_v3'?'Shared signed-waveform reconstruction. Depth and imaging require compatible independent waveform templates. Conditional candidates are not validated recovered events. ':'Historical saved reconstruction; displayed maps remain experimental legacy results. ')+(data.limitations||[]).join(' ');
  options('gegi-event',data.event_index.map(e=>({id:String(e.event_id),label:'Primary '+e.event_id+' · '+e.truth_edep_keV+' keV deposited'})));
  options('gegi-channel',data.channels.map(c=>({id:String(c.id),label:c.name+' · contact '+c.id+' · '+c.potential_V+' V'})));
  if(prior&&data.event_index.some(e=>String(e.event_id)===prior.event))$('gegi-event').value=prior.event;
  if(prior&&data.channels.some(c=>String(c.id)===prior.channel))$('gegi-channel').value=prior.channel;
  gegiSavedFiles(job);
  $('gegi-result').hidden=runDetailKind!=='standard';$('gegi-result').scrollIntoView({behavior:'smooth'});await loadGeGIEvent();
}
function clearGeGIEvent(message){
  if(gegiResult)gegiResult.event=null;resetGeGIDigital();gegiSignalJourney(gegiResult,null);$('gegi-plots').replaceChildren();$('gegi-event-files').replaceChildren();$('gegi-event-record').textContent='';$('gegi-truth-record').textContent='';$('gegi-event-filter').textContent='';$('gegi-cones').textContent='';$('gegi-event-summary').textContent=message;
}
async function loadGeGIEvent(){
  const context=gegiResult;if(!context)return;const id=Number($('gegi-event').value),generation=++gegiEventGeneration;
  clearGeGIEvent(context.data.event_index.length?'Loading saved primary '+id+'…':'No nonzero deposits in this run. Counts and the original denominator remain above.');
  if(!context.data.event_index.length)return;
  if(!context.data.event_index.some(e=>e.event_id===id)){$('gegi-event-summary').textContent='Select an offered original primary ID.';return;}
  try{
    const reply=await api('/api/workflow/gegi-event?'+gegiPartQuery(context,{event:String(id)}));
    if(context!==gegiResult||generation!==gegiEventGeneration||Number($('gegi-event').value)!==id)return;
    context.event=gegiEventIdentity(reply,context,id);showGeGIEvent();showGeGIDigital();
  }catch(e){if(context===gegiResult&&generation===gegiEventGeneration)$('gegi-event-summary').textContent='Cannot load saved primary '+id+': '+e.message+' Select another event or reopen results to retry.';}
}
function gegiTracePlot(trace,key,label,unit,{neighbor=null,names=null,digital=false,triggerRelative=false,sampleCaption=null,threshold=null}={}){
  const figure=node('figure',undefined,'plot');figure.append(node('h3',label+' · '+unit));
  const series=[trace,neighbor].map(item=>({times:item?.time_ns,values:item?.[key]}));
  const valid=({times,values})=>Array.isArray(times)&&Array.isArray(values)&&times.length===values.length&&times.length&&times.every(Number.isFinite)&&values.every(Number.isFinite);
  if(!valid(series[0])){figure.append(node('p',(digital?'No digital ':'No saved ')+label.toLowerCase()+' waveform for this channel.','muted'));return figure;}
  if(!valid(series[1]))series.pop();
  let ymin=0,ymax=threshold??0,xmin=Infinity,xmax=-Infinity;
  for(const {times,values} of series){for(const v of values){ymin=Math.min(ymin,v);ymax=Math.max(ymax,v);}xmin=Math.min(xmin,times[0]);xmax=Math.max(xmax,times.at(-1));}
  const span=ymax-ymin||1,xspan=xmax-xmin||1;
  const x=t=>55+620*(t-xmin)/xspan,y=v=>180-145*(v-ymin)/span;
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 720 220');svg.setAttribute('role','img');svg.setAttribute('aria-label',label+' against time '+(triggerRelative?'relative to trigger ':'')+'in ns, '+unit);
  if(threshold!==null){
    const line=document.createElementNS(ns,'line');
    for(const [key,value] of Object.entries({x1:x(xmin),x2:x(xmax),y1:y(threshold),y2:y(threshold),stroke:'#645742','stroke-dasharray':'2 4'}))line.setAttribute(key,value);
    svg.append(line);
  }
  series.forEach(({times,values},index)=>{const line=document.createElementNS(ns,'polyline');line.setAttribute('points',values.map((v,i)=>x(times[i])+','+y(v)).join(' '));line.setAttribute('fill','none');line.setAttribute('stroke',index?'#774597':'#007d8a');line.setAttribute('stroke-width',digital?'2':'1.4');if(index)line.setAttribute('stroke-dasharray','5 3');svg.append(line);});
  if(triggerRelative)series.forEach(({times,values},index)=>times.forEach((t,i)=>{
    const value=values[i],mark=document.createElementNS(ns,'circle'),detail=document.createElementNS(ns,'title');
    mark.setAttribute('cx',x(t));mark.setAttribute('cy',y(value));mark.setAttribute('r',2.5);mark.setAttribute('fill',index?'#774597':'#007d8a');
    detail.textContent=(names?names[index]+' · ':'')+t+' ns · '+value+' '+unit;mark.append(detail);svg.append(mark);
  }));
  const tick=v=>digital?String(Number(v.toPrecision(4))):String(v);
  for(const [x,y,text]of [[4,25,tick(ymax)],[4,185,tick(ymin)],[55,207,String(xmin)+' ns'],[555,207,String(xmax)+' ns']]){const t=document.createElementNS(ns,'text');t.setAttribute('x',x);t.setAttribute('y',y);t.textContent=text;svg.append(t);}
  if(triggerRelative){const t=document.createElementNS(ns,'text');t.setAttribute('x',365);t.setAttribute('y',207);
    t.setAttribute('text-anchor','middle');t.textContent='Time relative to trigger';svg.append(t);}
  const caption=sampleCaption||(digital?names[0]+' (solid)'+(series.length===2?' · '+names[1]+' (dashed)':'')+' · '+series[0].times.length+' modeled samples.':'Saved signed samples; '+series[0].times.length+' original analog time points.');
  figure.append(svg,node('figcaption',caption,'muted'));return figure;
}

function resetGeGIDigital(){
  ++gegiDigitalGeneration;if(gegiResult)gegiResult.digital=null;
  $('gegi-digital-status').textContent='Select an original primary to inspect its digital readout.';
  $('gegi-digital-content').hidden=true;
  for(const id of ['gegi-digital-position','gegi-digital-measurements','gegi-digital-plots','gegi-digital-strip','gegi-digital-neighbor'])$(id).replaceChildren();
}
async function showGeGIDigital(){
  const context=gegiResult,event=context?.event;
  if(!$('gegi-digital-panel').open){++gegiDigitalGeneration;return;}
  if(!event||context.digital)return;
  const generation=++gegiDigitalGeneration,status=$('gegi-digital-status');
  status.textContent='Modeling digital readout for original primary '+event.event_id+'…';
  try{
    const reply=await api('/api/workflow/gegi-digital?'+gegiPartQuery(context,{event:String(event.event_id)}));
    if(context!==gegiResult||event!==context.event||generation!==gegiDigitalGeneration||!$('gegi-digital-panel').open)return;
    gegiPartIdentity(reply,context,'gegi_multichannel_digital_v1');
    const digital=reply.digital,channels=digital?.readout?.channels;
    if(reply.event_id!==event.event_id||!(digital?.status==='unavailable'||digital?.status==='available'&&Array.isArray(channels)&&channels.length===34&&channels.every((c,i)=>c.contact_id===context.data.channels[i].id)))throw Error('Digital response differs from the selected primary or electrode census.');
    context.digital=digital;
    if(digital.status==='unavailable'){status.textContent=digital.reason;return;}
    const {readout,topology,position,pairs}=digital,{profile,calibration}=readout;
    status.textContent='Original primary '+event.event_id+' · '+profile.sample_period_ns+' ns samples · signed '+profile.adc_bits+'-bit ADC.'+(readout.status==='partial'?' Incomplete acquisition window.':'');
    $('gegi-digital-calibration').textContent='Synthetic electronics · independent '+calibration.pulser_energy_keV+' keV pulser · slow flat top calibrated in keV and signed fast area in V·ns (also shown in pulser-equivalent keV). Noise '+(readout.noise_seed===null?'disabled.':'seed '+readout.noise_seed+'.');
    renderGeGIDigitalPosition(context,topology,position,pairs,digital.trigger_energies);
    options('gegi-digital-strip',context.data.channels.map(c=>({id:String(c.id),label:c.name+' · contact '+c.id})));
    const first=topology.x_contact_id??topology.collecting_contact_ids[0];
    if(first!==undefined)$('gegi-digital-strip').value=String(first);
    $('gegi-digital-content').hidden=false;gegiDigitalNeighbors();
  }catch(e){if(context===gegiResult&&event===context.event&&generation===gegiDigitalGeneration&&$('gegi-digital-panel').open){context.digital=null;status.textContent='Cannot load digital readout. '+e.message+' Close and reopen this panel to retry.';}}
}
function gegiDigitalValue(value,unit=''){return Number.isFinite(value)?String(Number(value.toPrecision(6)))+(unit?' '+unit:''):'Unavailable';}
function gegiDigitalNeighborNames(context,ids){return (ids||[]).map(id=>context.data.channels.find(c=>c.id===id)?.name||'contact '+id).join(', ');}
function renderGeGIDigitalPosition(context,topology,position,pairs,triggerEnergies){
  const target=$('gegi-digital-position');target.replaceChildren();
  if(Array.isArray(triggerEnergies)){
    target.append(node('h3','Energy per ADC trigger'));
    if(!triggerEnergies.length)target.append(node('p','No two-face trigger in the sampled waveform.'));
    for(const trigger of triggerEnergies){
      const time=gegiDigitalValue(trigger.trigger_time_ns,'ns');
      const reason=trigger.flags.map(flag=>flag.replaceAll('_',' ')).join(', ');
      const energy=Number.isFinite(trigger.energy_keV)?gegiDigitalValue(trigger.energy_keV,'keV'):'Unavailable'+(reason?' · '+reason:'');
      target.append(node('p',time+' · '+energy+' · X sum '+gegiDigitalValue(trigger.x_sum_keV,'keV')+' · Y sum '+gegiDigitalValue(trigger.y_sum_keV,'keV')));
    }
  }
  const collectors=gegiDigitalNeighborNames(context,topology.collecting_contact_ids)||'none';
  target.append(node('p','Strips and guards above '+topology.threshold_keV+' keV · '+collectors+'.'));
  if(topology.status!=='conditional_single_pixel'){
    if(pairs?.pairings?.length)renderGeGIDigitalPairs(context,target,pairs);
    else target.append(node('p','Position unavailable. '+topology.reason,'muted'));
    return;
  }
  target.append(node('p','Conditional single-pixel candidate · '+gegiDigitalValue(topology.energy_keV,'keV')+' averaged across the two faces. Signals on the same pixel can overlap.'));
  if(!position){target.append(node('p','Sub-strip position calibration is unavailable.','muted'));return;}
  const scope={matching_saved_fields:'matching saved simulation fields',nominal_transfer:'nominal transfer to a different field solution',source_identity_mismatch:'incompatible model or field identity'}[position.calibration_source_status];
  const hasEstimate=position.status!=='unavailable'||position.depth?.status==='estimated';
  const coverage=hasEstimate&&position.calibration_pair_coverage==='unverified_cross_strip_transfer'?' · unverified transfer across strip pairs':'';
  target.append(node('p','Sub-strip calibration · '+position.calibration_reference_energy_keV+' keV simulated injections'+(scope?' · '+scope:'')+coverage+'.'+(position.mode==='cfd_conditioned'?' The XY slot tables use the estimated depth.':''),'muted'));
  const list=node('ul');
  for(const family of ['x','y']){
    const axis=position[family];if(!axis)continue;
    const name=gegiDigitalNeighborNames(context,[axis.contact_id]);
    const neighbors=gegiDigitalNeighborNames(context,axis.neighbor_contact_ids);
    const result=Number.isFinite(axis.position_mm)?'slot '+axis.slot+' (0–8) · '+gegiDigitalValue(axis.position_mm,'mm'):'unavailable · '+String(axis.reason||axis.status).replaceAll('_',' ');
    const center=Number.isFinite(axis.position_mm)?' strip center ':' strip-center fallback ';
    list.append(node('li',family.toUpperCase()+' · '+name+center+gegiDigitalValue(axis.strip_center_mm,'mm')+(neighbors?' · neighbors '+neighbors:'')+' · signed ratio '+gegiDigitalValue(axis.ratio)+' · '+result));
  }
  if(position.depth){
    const depth=position.depth,z=Number.isFinite(depth.position_mm)?gegiDigitalValue(depth.position_mm,'mm from detector midplane'):'unavailable · '+depth.status.replaceAll('_',' ');
    list.append(node('li','Z · preamp 50% crossing difference (X − Y) '+gegiDigitalValue(depth.cfd_difference_ns,'ns')+' · '+z));
  }
  target.append(list,node('p','The signed ratio is the higher-coordinate neighbor’s fast signal minus the lower-coordinate neighbor’s fast signal, divided by the collecting strip’s slow energy.','muted'));
  if(position.pooled_axes){
    const compare=node('details'),axes=node('ul');
    compare.append(node('summary','Pooled XY calibration comparison'),node('p','Uses one ratio table per strip across the modeled depths.','muted'));
    for(const family of ['x','y']){
      const axis=position.pooled_axes[family],estimate=Number.isFinite(axis.position_mm)?'slot '+axis.slot+' (0–8) · '+gegiDigitalValue(axis.position_mm,'mm'):'unavailable · '+axis.status.replaceAll('_',' ');
      axes.append(node('li',family.toUpperCase()+' · '+estimate));
    }
    compare.append(axes);target.append(compare);
  }
  if(position.calibration_sha256)target.append(savedIdentity('Sub-strip calibration identity',position.calibration_kind+' · SHA256 '+position.calibration_sha256));
}
function renderGeGIDigitalPairs(context,target,pairs,energyOnly=false){
  const status={unique_energy_pairing:'One energy-compatible pairing',ambiguous_energy_pairing:'Both pairings are energy-compatible',incompatible_energies:'Neither pairing passes the energy tolerance'}[pairs.status]||'Pairing unresolved';
  target.append(node('h3','Two-site strip pairings'),node('p',status+'.'));
  if(pairs.source_line){
    const {energy_keV,measured_minus_line_keV}=pairs.source_line;
    target.append(node('p','Configured photon energy '+gegiDigitalValue(energy_keV,'keV')+' · measured X/Y average '+gegiDigitalValue(pairs.energy_keV,'keV')+' · measured minus configured '+(measured_minus_line_keV>0?'+':'')+gegiDigitalValue(measured_minus_line_keV,'keV')+'.','muted'));
  }
  if(pairs.compton_order_scope&&pairs.compatible_pairing_count>0)target.append(node('p','Compton scatter angles use the measured energy at both sites and assume one fully absorbed photon whose first scatter is on a free electron at rest.','muted'));
  if(pairs.reason)target.append(node('p',pairs.reason.replaceAll('_',' '),'muted'));
  const list=node('ol',undefined,'gegi-pairings');
  for(const pairing of pairs.pairings){
    const row=node('li'),sites=node('ul');
    row.append(node('strong',pairing.energy_compatible?'Energy-compatible':'Energy-incompatible'));
    for(const [index,site] of pairing.sites.entries()){
      const x=energyOnly?dualStripLabel('X',site.x_contact_id):gegiDigitalNeighborNames(context,[site.x_contact_id]);
      const y=energyOnly?dualStripLabel('Y',site.y_contact_id):gegiDigitalNeighborNames(context,[site.y_contact_id]);
      let text='Site '+(index+1)+' · '+x+' '+gegiDigitalValue(site.x_energy_keV,'keV')+' ↔ '+y+' '+gegiDigitalValue(site.y_energy_keV,'keV');
      if(energyOnly?pairing.energy_compatible:site.energy_compatible)text+=' · pair energy '+gegiDigitalValue(site.energy_keV,'keV');
      if(site.position_mm?.length===3&&site.position_mm.every(Number.isFinite))text+=' · modeled XYZ ('+site.position_mm.map(v=>gegiDigitalValue(v)).join(', ')+') mm';
      const cfd=site.position?.depth?.cfd_difference_ns;
      if(Number.isFinite(cfd))text+=' · X − Y timing '+gegiDigitalValue(cfd,'ns');
      const item=node('li',text);
      if(energyOnly&&pairing.pixel_depths?.[index])item.append(node('p',dualApparentDepth(pairing.pixel_depths[index])));
      sites.append(item);
    }
    row.append(sites);
    if(pairing.energy_compatible){
      if(pairing.compton_orders?.length){
        const orders=node('ul');
        for(const order of pairing.compton_orders){
          const [first,second]=order.site_index_order.map(i=>'Site '+(i+1));
          const outcome=order.kinematically_allowed
            ?'allowed by energy model · scatter angle '+gegiDigitalValue(order.half_angle_deg)+'°'
            :'excluded by energy model';
          orders.append(node('li',first+' → '+second+' · '+outcome));
        }
        const allowed=pairing.compton_orders.filter(order=>order.kinematically_allowed).length;
        row.append(node('p',energyOnly?allowed+' of '+pairing.compton_orders.length+' interaction orders allowed by energy':
          'Candidate interaction orders from energy'),orders);
      }else row.append(node('p','Energy-based interaction orders are unavailable in this record.','muted'));
      if(!energyOnly){
        const coneCount=pairing.cones?.length||0;
        const missingPosition=pairing.sites.some(site=>site.position_mm?.length!==3||!site.position_mm.every(Number.isFinite));
        const spatial=coneCount?coneCount+' conditional spatial cone'+(coneCount===1?'':'s')+'.'
          :missingPosition?'Spatial cone unavailable. Both sites need modeled XYZ positions.'
          :'Spatial cone unavailable for this pairing.';
        row.append(node('p',spatial,'muted'));
      }
    }
    if(pairing.flags?.length)row.append(node('p',pairing.flags.map(f=>f.replaceAll('_',' ')).join(' · '),'muted'));
    list.append(row);
  }
  target.append(list);
}
function gegiDigitalNeighbors(){
  const context=gegiResult;if(!context?.digital)return;
  const strip=context.data.channels.find(c=>c.id===Number($('gegi-digital-strip').value));
  const neighbors=strip&&!strip.guard?context.data.channels.filter(c=>!c.guard&&c.family===strip.family&&Math.abs(c.strip_index-strip.strip_index)===1):[];
  options('gegi-digital-neighbor',neighbors.length?neighbors.map(c=>({id:String(c.id),label:c.name+' · contact '+c.id})):[{id:'',label:'No adjacent strip'}]);
  $('gegi-digital-neighbor').disabled=!neighbors.length;renderGeGIDigitalPlots();
}
function renderGeGIDigitalPlots(){
  const context=gegiResult,readout=context?.digital?.readout;if(!readout)return;
  const ids=['gegi-digital-strip','gegi-digital-neighbor'].map(id=>Number($(id).value));
  const channels=ids.map(id=>readout.channels.find(c=>c.contact_id===id)),names=ids.map(id=>gegiDigitalNeighborNames(context,[id]));
  const target=$('gegi-digital-measurements');target.replaceChildren();
  channels.forEach((c,i)=>{if(c)target.append(node('p',names[i]+' · slow '+gegiDigitalValue(c.slow_energy_keV,'keV')+' · signed fast '+gegiDigitalValue(c.fast_area_V_ns,'V·ns')+' · '+gegiDigitalValue(c.fast_signal_keV_equiv,'keV equivalent')+' · preamp 50% timing '+gegiDigitalValue(c.preamp_cfd50_ns,'ns')+(c.flags.length?' · '+c.flags.map(f=>f.replaceAll('_',' ')).join(', '):''),'muted'));});
  const plots=$('gegi-digital-plots');plots.replaceChildren();
  for(const [key,label,unit] of [['adc_code','Preamplifier ADC','signed code'],['fast_V','Fast shaped signal','V'],['slow_V','Slow trapezoid','V']]){
    plots.append(gegiTracePlot(channels[0]?.trace,key,label,unit,{neighbor:channels[1]?.trace,names,digital:true}));
  }
}
function showGeGIEvent(preserveJourney=false){
  const context=gegiResult;if(!context||!context.event)return;const event=context.event,id=Number($('gegi-channel').value),meta=context.data.channels.find(c=>c.id===id);$('gegi-plots').replaceChildren();
  if(!preserveJourney)gegiSignalJourney(context,event);gegiEventFiles(context,event);
  const channel=(event.channels||[]).find(c=>c.contact_id===id);$('gegi-event-summary').textContent='Original primary '+event.event_id+' · truth Edep '+event.truth_edep_keV+' keV · '+(event.status||'recorded')+' · '+(meta?.name||'channel '+id)+' reconstructed energy '+metricValue(channel?.reconstructed_energy_keV)+' keV'+(channel?.rejection_reason?' · '+channel.rejection_reason:'')+'. Each strip family measures the same deposited energy; X and Y energies are not added together.';
  const use=event.reconstruction?.signal_use;
  if(use){const spectrum=use.spectroscopy;$('gegi-event-summary').textContent+=' Pulse-group energy: '+(spectrum.accepted?metricValue(spectrum.energy_keV)+' keV (fixed-gain X/Y average, including collecting guards)':'unavailable · '+spectrum.reason.replaceAll('_',' '))+'. Imaging: '+(use.conditional_candidate_count?use.conditional_candidate_count+' conditional candidates':'no supported candidate')+'.';if(use.guard.collecting_ids.length)$('gegi-event-summary').textContent+=' Guard collection contributes energy without a strip position.';if(use.adjacent_strip_pairs.length)$('gegi-event-summary').textContent+=' Adjacent strips are retained separately; charge sharing and interaction count remain unresolved.';}
  else if(event.reconstruction?.kind==='gegi_saved_signal_hypotheses_v3')$('gegi-event-summary').textContent+=' Reconstruction: '+(event.reconstruction.reason||event.reconstruction.status).replaceAll('_',' ')+'.';
  $('gegi-event-filter').textContent=context.job.name+(context.data.saved_derivative_name?' · reconstruction derivative '+context.data.saved_derivative_name:'')+' · original primary '+event.event_id+' · contact '+id+'. Raw LH5: evtid = '+event.event_id+'; normalized transport/stream/events.jsonl and response/results.json: event_id = '+event.event_id+'. Channel records: contact_id = '+id+'. Transport deposits use detector position_mm (mm), energy_keV (keV) and time_ns (ns); charge/readout plots use their saved local time origin in ns.'+(context.data.saved_derivative_name?' Signal and stage files remain in the original run; reconstruction records come from this derivative’s results.json.':'');
  $('gegi-event-record').textContent=JSON.stringify({event_id:event.event_id,status:event.status,reconstruction:event.reconstruction??null,channel:channel||null},null,2);
  $('gegi-truth-record').textContent=JSON.stringify({purpose:'Transport truth for evaluation only; not used to select a reconstructed strip pairing or scatter order.',event_id:event.event_id,truth_edep_keV:event.truth_edep_keV,primary_time_ns:event.primary_time_ns??null,steps:event.steps??null,transport_flags:event.transport_flags??null},null,2);
  if(!$('gegi-plots').hidden){if(channel?.trace)for(const [key,label,unit]of [['charge_fC','Induced charge','fC'],['current_nA','Induced current','nA'],['preamp_V','Preamplifier','V'],['shaped_V','Shaped signal','V']])$('gegi-plots').append(gegiTracePlot(channel.trace,key,label,unit));else $('gegi-plots').append(node('p','No saved native/readout waveform for this event and channel. Failed quantities remain unknown.','muted'));}
  showGeGICones();
}
function showGeGICones(){
  const context=gegiResult,event=context?.event;if(!event){$('gegi-cones').textContent='No selected event loaded.';return;}
  if(!context.imaging){$('gegi-cones').textContent='Open this panel to load the saved run image and selected-event cone records.';return;}
  const cones=(context.imaging.cones||[]).filter(c=>c.event_id===event.event_id);$('gegi-cones').textContent=cones.length?JSON.stringify(cones,null,2):'No accepted Compton cone for this event. '+(event.reconstruction?.reason||event.rejection_reason||'Read the saved candidate and ambiguity counts.');
}
async function showGeGIImaging(){
  const context=gegiResult;if(!context||!$('gegi-imaging-panel').open){++gegiImagingGeneration;return;}
  if(context.imaging){renderGeGIImaging();showGeGICones();return;}
  if(!context.data.imaging_available){$('gegi-imaging-status').textContent='No saved run imaging is available.';return;}
  const generation=++gegiImagingGeneration;$('gegi-imaging').replaceChildren();$('gegi-imaging-status').textContent='Loading saved run imaging…';
  try{
    const reply=gegiPartIdentity(await api('/api/workflow/gegi-imaging?'+gegiPartQuery(context)),context,'gegi_multichannel_imaging_v1');
    if(context!==gegiResult||generation!==gegiImagingGeneration||!$('gegi-imaging-panel').open)return;
    if(!reply.imaging||typeof reply.imaging!=='object')throw Error('Saved GeGI imaging data are unavailable.');
    context.imaging=reply.imaging;renderGeGIImaging();showGeGICones();
  }catch(e){if(context===gegiResult&&generation===gegiImagingGeneration&&$('gegi-imaging-panel').open)$('gegi-imaging-status').textContent='Cannot load saved run imaging: '+e.message+' Close and reopen this panel to retry.';}
}
function renderGeGIImaging(){
  const image=gegiResult?.imaging;if(!image||!$('gegi-imaging-panel').open)return;const target=$('gegi-imaging');target.replaceChildren();
  if(image.method==='gegi_standalone_saved_reconstruction_v3'){
    $('gegi-imaging-status').textContent=metricValue(image.conditional_candidate_groups)+' groups with conditional imaging candidates · '+metricValue(image.validated_recovered_groups)+' validated recovered groups. Pulse energy remains available when both faces have accepted readout, even if imaging is unresolved. Open an event to inspect its energy and saved signals.';
    target.append(node('p','No source map is created from unsupported depth or unvalidated conditional hypotheses. Fixed energy readout, all electrode signals and the exact saved reconstruction reason remain available.','muted'));return;
  }
  $('gegi-imaging-status').textContent='Saved legacy map · experimental reconstruction. '+(image.method||'Recorded Compton reconstruction')+' · '+metricValue(image.accepted_events)+' accepted events · '+metricValue(image.rejected_events)+' rejected · '+metricValue(image.ambiguous_events)+' ambiguous. '+(image.limitations||[]).join(' ');
  const x=image.azimuth_deg,y=image.elevation_deg,values=image.values;if(!Array.isArray(x)||!x.length||!Array.isArray(y)||!y.length||!Array.isArray(values)||values.length!==y.length||!x.every(Number.isFinite)||!y.every(Number.isFinite)||values.some(row=>!Array.isArray(row)||row.length!==x.length||!row.every(v=>Number.isFinite(v)&&v>=0))){target.append(node('p','No saved direction map is available. Candidate counts and cone records are retained.','muted'));return;}
  let maximum=0;for(const row of values)for(const v of row)maximum=Math.max(maximum,v);
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 720 380');svg.setAttribute('role','img');svg.setAttribute('aria-label','Compton backprojection, azimuth and elevation in detector coordinates');
  for(let j=0;j<y.length;j++)for(let i=0;i<x.length;i++){const rect=document.createElementNS(ns,'rect'),fraction=maximum?values[j][i]/maximum:0;rect.setAttribute('x',55+620*i/x.length);rect.setAttribute('y',20+300*(y.length-j-1)/y.length);rect.setAttribute('width',620/x.length+.1);rect.setAttribute('height',300/y.length+.1);rect.setAttribute('fill','rgb('+Math.round(242-225*fraction)+','+Math.round(247-115*fraction)+','+Math.round(249-105*fraction)+')');svg.append(rect);}
  for(const [px,py,text]of [[55,345,'Azimuth '+x[0]+'°'],[525,345,String(x[x.length-1])+'°'],[4,25,String(y[y.length-1])+'°'],[4,320,String(y[0])+'°'],[55,372,'Elevation increases upward; detector +z is +90°.']]){const label=document.createElementNS(ns,'text');label.setAttribute('x',px);label.setAttribute('y',py);label.textContent=text;svg.append(label);}target.append(svg,node('p','Saved backprojection values; maximum '+maximum+'. This image uses reconstructed channel information. Truth deposit positions remain separate.','muted'));
}
$('gegi-event').onchange=loadGeGIEvent;$('gegi-channel').onchange=()=>showGeGIEvent();$('gegi-imaging-panel').ontoggle=showGeGIImaging;
$('gegi-digital-panel').ontoggle=showGeGIDigital;$('gegi-digital-strip').onchange=gegiDigitalNeighbors;$('gegi-digital-neighbor').onchange=renderGeGIDigitalPlots;
async function openResult(job){$('run-stage-details').open=false;openRunDetail();showResultTab('overview');if(job.workflow_kind==='local_gegi_workflow_v1')return openGeGIResult(job);if(job.execution_contract==='serial_batches_v3')return openBatchResult(job);const prior=result?.job.name===job.name&&result?.job.configuration_sha256===job.configuration_sha256?{id:Number($('event').value),groupIndex:Number($('group').value)}:null;showRun(job);resetResultOptions();const generation=++resultGeneration;plotGeneration++;result=null;$('plots').replaceChildren();$('result').hidden=true;try{const responses=await Promise.all([artifact(job.name,'response/run.json'),artifact(job.name,'COMPLETE.json')]);const [report,complete]=await Promise.all(responses.map(r=>r.json()));if(generation!==resultGeneration||selectedJob!==job.name)return;const summaryHash=complete.artifacts?.['response/summary.html']?.sha256;if(complete.configuration_sha256!==job.configuration_sha256||!summaryHash||report.artifacts?.['summary.html']!==summaryHash||report.source_id!==undefined&&report.source_id!==job.selection.source)throw Error('Saved result and selected run identities differ.');let records=[],traces=[];if(report.cases){records=report.cases;}else{const files=await Promise.all([artifact(job.name,'response/scalars.jsonl'),artifact(job.name,'response/traces.jsonl')]);const texts=await Promise.all(files.map(r=>r.text()));if(generation!==resultGeneration||selectedJob!==job.name)return;[records,traces]=texts.map(s=>s.trim().split('\n').filter(Boolean).map(JSON.parse));}if(generation!==resultGeneration||selectedJob!==job.name)return;result={job,report,records,traces,summaryHash};showResultSummary();loadResultOptions(result);$('batch-navigation').hidden=true;savedArtifacts(job,complete);$('result').hidden=runDetailKind!=='standard';$('result-heading').textContent=job.name+' · '+job.selection.detector+' · '+savedSourceLabel(job.selection)+' · '+job.selection.primary_count+' original primaries';const ids=selectablePrimaryIds(records);options('event',primaryOptions(ids,result.records,result.traces));const choice=prior&&ids.includes(prior.id)?prior:firstSavedWaveform(records,traces);if(choice)$('event').value=String(choice.id);if(ids.length)showEvent(choice?.groupIndex);else clearSavedSelection('No nonzero deposits in this run. Initial counts and denominator are retained.');$('result').scrollIntoView({behavior:'smooth'});}catch(e){if(generation===resultGeneration&&selectedJob===job.name)throw e;}}
function resetSpectrum(){spectrumGeneration++;if(result)result.spectrum=null;$('spectrum-panel').hidden=true;$('spectrum-panel').open=false;$('spectrum-status').textContent='';$('spectrum-content').replaceChildren();}
function resetResultOptions(){resultOptionsGeneration++;if(result)result.options=null;for(const id of ['feature-panel','acquisition-panel']){$(id).hidden=true;$(id).open=false;}resetFeatures();resetAcquisition();resetSpectrum();$('result-options-status').textContent='';}
function resultOptionsIdentity(reply,job){if(reply.kind!=='local_saved_result_options_v1'||reply.name!==job.name||reply.configuration_sha256!==job.configuration_sha256||typeof reply.feature_export_present!=='boolean'||typeof reply.acquisition_export_present!=='boolean'||!(reply.spectrum_file===null&&reply.spectrum_scope===null||['results/histograms.json','response/histograms.json'].includes(reply.spectrum_file)&&reply.spectrum_scope==='full_run'))throw Error('Saved result options and selected run identities differ.');return reply;}
async function resultOptionsRequest(job){return api('/api/workflow/result-options?'+new URLSearchParams({name:job.name}));}
function configureSpectrum(context){
  resetSpectrum();if(context!==result||!context.options)return;
  showResultSummary();
  const options=context.options,page=context.page;
  if(options.spectrum_file)context.spectrum={file:options.spectrum_file,scope:'full_run',initial:context.job.selection.primary_count};
  else if(page){const saved=page.artifacts?.find(a=>/^batches\/b[0-9]{10}\/response\/histograms\.json$/.test(a.file));if(saved)context.spectrum={file:saved.file,scope:'selected_batch',batch:page.batch_index,batch_sha256:page.batch_sha256,initial:page.batch_primary_count};}
  if(!context.spectrum){const note=node('p','No energy spectrum was saved for this run. Open Events & waveforms or Data files to inspect its saved results.','muted');note.dataset.spectrumNote='true';$('result-summary').append(note);return;}
  $('spectrum-panel').hidden=false;$('spectrum-status').textContent=(context.spectrum.scope==='full_run'?'Full saved run':'Selected sealed batch '+context.spectrum.batch)+' · original raw-count histograms.';if(resultTab==='overview')$('spectrum-panel').open=true;
}
async function loadResultOptions(context){
  if(context!==result)return;resetResultOptions();const generation=resultOptionsGeneration,runGeneration=resultGeneration;let received=false;
  try{const raw=await resultOptionsRequest(context.job);received=true;const reply=resultOptionsIdentity(raw,context.job);if(generation!==resultOptionsGeneration||runGeneration!==resultGeneration||context!==result||selectedJob!==context.job.name)return;context.options=reply;$('feature-panel').hidden=!reply.feature_export_present;$('acquisition-panel').hidden=!reply.acquisition_export_present;configureSpectrum(context);if(context.page)batchArtifacts(context.job,context.page);}
  catch(e){if(generation===resultOptionsGeneration&&runGeneration===resultGeneration&&context===result){if(!received){context.options={spectrum_file:null};configureSpectrum(context);}$('result-options-status').textContent='Saved analysis availability could not be checked. Reopen Control to retry. '+e.message;}}
}
function histogramData(histogram,expectedInitial){
  const counts=histogram?.normalization_denominators,integer=n=>Number.isSafeInteger(n)&&n>=0;
  if(histogram?.width_keV!==5||!Array.isArray(histogram.bins)||!counts||!integer(counts.initial_primaries)||counts.initial_primaries<1||counts.initial_primaries!==expectedInitial||!integer(counts.zero_deposit_primaries)||counts.zero_deposit_primaries>counts.initial_primaries||!integer(counts.groups)||!integer(counts.accepted)||counts.accepted>counts.groups||counts.nonzero_primaries!==undefined&&counts.nonzero_primaries!==counts.initial_primaries-counts.zero_deposit_primaries)throw Error('Saved spectrum initial census or pulse counts differ.');
  const allowed=['deposited_per_decay','deposited_per_group','native_terminal_charge','window_charge','preamp_charge_equivalent','analog_shaped_equivalent','accepted_peak_ADC'],seen=new Set(),stages=new Map(allowed.map(s=>[s,new Map()]));
  for(const row of histogram.bins){const key=row.stage+':'+row.bin;if(!stages.has(row.stage)||!integer(row.count)||row.count===0||!Number.isInteger(row.bin)||row.bin< -1||row.bin>1000||seen.has(key)||row.lower_keV!==(row.bin===-1?null:-1000+5*row.bin)||row.upper_keV!==(row.bin===1000?null:-1000+5*(row.bin+1)))throw Error('Saved spectrum contains invalid or repeated bins.');seen.add(key);stages.get(row.stage).set(row.bin,row.count);}
  const series=[{stage:'deposited_per_decay',title:'Truth deposited energy Edep · per initial primary',denominator:counts.initial_primaries,color:'#007d8a'},{stage:'accepted_peak_ADC',title:'Readout equivalent energy · accepted pulse groups',denominator:counts.groups,color:'#b56c15'}].map(item=>({...item,bins:stages.get(item.stage)}));
  for(const item of series){item.total=[...item.bins.values()].reduce((a,b)=>a+b,0);item.underflow=item.bins.get(-1)||0;item.overflow=item.bins.get(1000)||0;item.inside=item.total-item.underflow-item.overflow;item.notSelected=item.denominator-item.total;if(!Number.isSafeInteger(item.total)||item.total!==(item.stage==='deposited_per_decay'?counts.initial_primaries:counts.accepted))throw Error('Saved spectrum totals differ from its complete census.');}
  return {counts,series,width_keV:histogram.width_keV};
}
function histogramFigure(series){
  const figure=node('figure',undefined,'plot');figure.append(node('h3',series.title));
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),add=(tag,attributes,text)=>{const child=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [key,value]of Object.entries(attributes))child.setAttribute(key,String(value));if(text!==undefined)child.textContent=String(text);svg.append(child);return child;};
  const [low,high,width]=series.domain??[-1000,4000,5],binCount=(high-low)/width;
  svg.setAttribute('viewBox','0 0 640 220');svg.setAttribute('role','img');svg.setAttribute('aria-label',series.title+'; energy in keV, raw counts per '+width+' keV bin');
  const left=60,right=620,top=18,bottom=167,maximum=Math.max(1,...[...series.bins.entries()].filter(([bin])=>bin>=0&&bin<binCount).map(([,n])=>n)),x=energy=>left+(energy-low)/(high-low)*(right-left),y=count=>bottom-count/maximum*(bottom-top);
  add('path',{d:'M'+left+','+top+'V'+bottom+'H'+right,fill:'none',stroke:'#69818c'});
  for(let i=0;i<=5;i++){const energy=low+(high-low)*i/5;add('path',{d:'M'+x(energy)+','+bottom+'v5',stroke:'#69818c'});add('text',{x:x(energy),y:bottom+20,'text-anchor':'middle'},energy);}
  add('text',{x:left-8,y:bottom,'text-anchor':'end'},0);add('text',{x:left-8,y:top+4,'text-anchor':'end'},maximum);add('text',{x:10,y:14},'Counts');add('text',{x:(left+right)/2,y:212,'text-anchor':'middle'},'Energy · keV ('+width+' keV bins)');
  // Missing stored bins are zero counts; step back to baseline across every gap.
  let path='M'+x(low)+','+y(0);for(let bin=0;bin<binCount;bin++){const count=series.bins.get(bin)||0;path+='V'+y(count)+'H'+x(low+width*(bin+1));}path+='V'+y(0);
  const curve=add('path',{d:path,fill:'none',stroke:series.color,'stroke-width':1.5});curve.setAttribute('data-series',series.stage);
  const unit=series.denominatorUnit??(series.stage==='deposited_per_decay'?'initial primaries':'pulse groups');
  figure.append(svg,node('figcaption','In range: '+series.inside+' · underflow (< '+String(low).replace('-','−')+' keV): '+series.underflow+' · overflow (≥ '+high+' keV): '+series.overflow+' · not selected: '+series.notSelected+' of '+series.denominator+' '+unit+'.','muted'));return figure;
}
async function loadSpectrum(){
  const context=result,descriptor=context?.spectrum,generation=++spectrumGeneration;if(!descriptor||$('spectrum-panel').hidden||!$('spectrum-panel').open)return;$('spectrum-content').replaceChildren();$('spectrum-status').textContent='Reading saved spectrum…';
  try{const response=await artifact(context.job.name,descriptor.file),histogram=await response.json();if(generation!==spectrumGeneration||context!==result||context.spectrum!==descriptor||selectedJob!==context.job.name||!$('spectrum-panel').open)return;const data=histogramData(histogram,descriptor.initial),counts=data.counts;if(descriptor.scope==='full_run'){context.summaryCounts=counts;showResultSummary(counts);}$('spectrum-status').textContent=(descriptor.scope==='full_run'?'Full saved run':'Selected sealed batch '+descriptor.batch)+' · '+counts.initial_primaries+' initial primaries (efficiency denominator) · '+counts.zero_deposit_primaries+' zero-deposit · '+(counts.initial_primaries-counts.zero_deposit_primaries)+' nonzero-deposit · '+counts.groups+' pulse groups · '+counts.accepted+' accepted.';const content=$('spectrum-content');content.append(node('p','Native failed groups: '+metricValue(counts.native_failed_groups)+' · readout rejected: '+metricValue(counts.readout_rejected)+' · saturated: '+metricValue(counts.saturated)+'. Counts are saved totals, not efficiencies or physical resolution. No fit, normalization or energy rescaling is applied.','muted'));const plots=node('div',undefined,'plot-grid');for(const series of data.series)plots.append(histogramFigure(series));content.append(plots,node('p','Truth includes the zero-deposit initial primaries. Reconstructed energy includes accepted pulse groups only; one primary may create several groups. This spectrum reads '+descriptor.file+' independently of the event page.','muted'));}
  catch(e){if(generation===spectrumGeneration&&context===result&&context.spectrum===descriptor&&$('spectrum-panel').open)$('spectrum-status').textContent='Saved spectrum unavailable. '+e.message;}
}
$('spectrum-panel').ontoggle=()=>{if($('spectrum-panel').open&&!$('spectrum-panel').hidden)loadSpectrum();else{spectrumGeneration++;$('spectrum-content').replaceChildren();}};
const savedFileGroups=[
  ['Settings and completion','resolved-config.json stores the exact saved setup. run.json and stage receipts record execution and inputs; COMPLETE.json records completed files. Use this run’s settings, independent of the next-run form.'],
  ['Raw radiation and geometry','transport/truth.lh5 contains the original radiation tables. run.mac records radiation commands and transport/run.json records execution. Geometry and source receipts describe the world and source. Radiation deposits and particle birth records do not describe carrier drift or complete particle trajectories.'],
  ['Event ledger and initial census','New nonzero-only decays/events JSONL chunks retain original nonzero IDs, daughter timing and raw-row references. Historical dense chunks may include zero deposits. manifest.json retains the complete initial/zero/nonzero census, each column’s units, coordinate transforms; transport/truth.lh5 retains the complete original radiation data. raw_row_index/raw_row_indices are zero-based within the referenced original table.'],
  ['Charge response and endpoints','response/truth.jsonl retains normalized deposits and identities used for charge response. signals.csv retains signed induced-equivalent charge samples in keV and time_since_origin_ns in ns. endpoints.jsonl/csv retains carrier endpoint, contact and cap flags; a small remaining signal does not establish complete collection.'],
  ['Readout and independent calibration','scalars.jsonl/csv retains primary summaries and pulse-group results, including peak ADC, reconstructed energy and rejection flags. traces.jsonl contains retained current samples with original-bin edges and analog preamp/shaper samples when saved; previews may be unavailable. response/run.json, readout-config.json and profile.json record readout settings and independent injection calibration; separate calibration files are listed when present. Truth Edep and reconstructed Erec remain different quantities.']
];
function savedFileGroup(file){if(/(^|\/)transport\/stream\//.test(file))return 2;if(/(^|\/)transport\//.test(file))return 1;if(/(^|\/)response\/(truth\.jsonl|signals\.csv|endpoints\.(jsonl|csv))$/.test(file))return 3;if(/(^|\/)(response|electronics)\//.test(file)||file==='results/histograms.json')return 4;return 0;}
function savedIdentity(title,text){const detail=node('details');detail.append(node('summary',title),node('small',text));return detail;}
function artifactSections(job,entries){const list=$('saved-artifacts');list.replaceChildren();for(const [index,[title,purpose]]of savedFileGroups.entries()){const present=entries.filter(e=>savedFileGroup(e.file)===index);if(!present.length)continue;const row=node('div');row.append(node('strong',title),node('p',purpose,'muted'));const identity=node('details');identity.append(node('summary','File sizes and exact identities'));for(const {file,stamp}of present){row.append(action('Download '+file,()=>download(job.name,file)));identity.append(node('small',file+' · '+(stamp?stamp.bytes+' bytes · SHA256 '+stamp.sha256:file==='COMPLETE.json'?'Completion inventory · binds every saved artifact':'Exact saved run file')));}row.append(identity);list.append(row);}}
function savedArtifacts(job,complete){const files=[
  'resolved-config.json','run.json','COMPLETE.json','decay-request.json',
  'transport/prepared.json','transport/geometry-report.json','transport/run.mac','transport/run.json','transport/truth.lh5',
  'transport/stream/manifest.json',...Object.keys(complete.artifacts).filter(f=>/^transport\/stream\/[^/]+\.jsonl$/.test(f)),
  'response/run.json','response/truth.jsonl','response/signals.csv','response/endpoints.jsonl','response/endpoints.csv','response/scalars.jsonl','response/scalars.csv','response/traces.jsonl',
  'electronics/profile.json','response/profile.json','response/readout-config.json','response/calibration.json','response/negative-injection.json','response/histograms.json','response/histograms.csv','response/summary.html'
];artifactSections(job,files.filter(f=>f==='COMPLETE.json'||complete.artifacts[f]).map(file=>({file,stamp:complete.artifacts[file]})));}
function flatBatchRecords(page){return page.records.flatMap(item=>[item.primary,...item.pulse_groups].filter(Boolean).map(record=>({...record,global_initial_id:item.global_initial_id,local_initial_id:item.local_initial_id,batch_index:item.batch_index,raw_truth:item.truth})));}
function pageIdentity(reply,job,batch,offset){if(reply.kind!=='local_batch_event_page_v1'||reply.name!==job.name||reply.configuration_sha256!==job.configuration_sha256||reply.batch_index!==batch||reply.offset!==offset||reply.limit!==100||!Array.isArray(reply.records)||reply.records.length>100||!Array.isArray(reply.traces)||typeof reply.batch_sha256!=='string'||! /^[0-9a-f]{64}$/.test(reply.batch_sha256))throw Error('Saved event page and selected run identities differ.');const sparse=reply.pagination_kind==='stored_nonzero_events_v1';if(sparse){const n=reply.batch_primary_count,z=reply.counts?.zero_deposit_primaries,a=reply.available_record_count;if(!Number.isSafeInteger(n)||n<1||!Number.isSafeInteger(z)||z<0||z>n||!Number.isSafeInteger(a)||a!==n-z||reply.nonzero_record_count!==a||reply.efficiency_denominator!==n||reply.counts?.initial_primaries!==n||offset>a||reply.records.length!==Math.min(100,a-offset)||reply.next_offset!==(offset+reply.records.length<a?offset+reply.records.length:null))throw Error('Saved nonzero page changed its initial census or denominator.');}let previous=-1;for(const [i,row]of reply.records.entries()){if(row.batch_index!==batch||!Number.isSafeInteger(row.local_initial_id)||row.local_initial_id<0||row.global_initial_id!==reply.batch_offset+row.local_initial_id||!Array.isArray(row.pulse_groups)||!row.primary||!row.truth||(sparse?(row.local_initial_id<=previous||row.local_initial_id>=reply.batch_primary_count||row.primary.zero_deposit!==false||!Array.isArray(row.truth.steps)||!row.truth.steps.some(step=>Number.isFinite(step.energy_keV)&&step.energy_keV!==0)):row.local_initial_id!==offset+i))throw Error('Incomplete saved primary identity.');previous=row.local_initial_id;}return reply;}
function selectablePrimaryIds(records){const zeros=new Set(records.filter(r=>r.zero_deposit===true||r.zero_ge===true).map(r=>r.initial_primary_id??r.event_id));return [...new Set(records.map(r=>r.initial_primary_id??r.event_id))].filter(id=>!zeros.has(id));}
async function openBatchResult(job){const prior=result?.job.name===job.name&&result?.job.configuration_sha256===job.configuration_sha256&&result?.page?{batch:result.page.batch_index,offset:result.page.offset,id:Number($('event').value),groupIndex:Number($('group').value)}:null;showRun(job);resultGeneration++;plotGeneration++;pageGeneration++;result={job,page:null,records:[],traces:[]};showResultSummary();loadResultOptions(result);clearSavedSelection('Saved page not loaded.');$('result').hidden=runDetailKind!=='standard';$('batch-navigation').hidden=false;$('result-heading').textContent=job.name+' · '+job.selection.detector+' · '+savedSourceLabel(job.selection)+' · '+job.selection.primary_count+' original primaries';$('batch-index').value=String(prior?.batch??0);$('page-offset').value=String(prior?.offset??0);$('saved-artifacts').replaceChildren();$('plots').replaceChildren();await loadBatchPage(prior);$('result').scrollIntoView({behavior:'smooth'});}
async function loadBatchPage(prior,savedPage=null){if(!result||result.job.execution_contract!=='serial_batches_v3')return;const context=result,job=context.job,batch=exactInteger($('batch-index').value,'Saved batch index',false),offset=exactInteger($('page-offset').value,'Nonzero event offset',false),generation=++pageGeneration,runGeneration=resultGeneration;plotGeneration++;resetSpectrum();context.page=null;context.records=[];context.traces=[];context.summaryHash=null;clearSavedSelection('Saved page not loaded.');$('saved-artifacts').replaceChildren();$('plots').replaceChildren();$('previous-page').disabled=true;$('next-page').disabled=true;$('page-status').textContent='Checking saved batch '+batch+'…';try{const reply=pageIdentity(savedPage||await api('/api/workflow/events?'+new URLSearchParams({name:job.name,batch:String(batch),offset:String(offset),limit:'100'})),job,batch,offset);if(generation!==pageGeneration||runGeneration!==resultGeneration||context!==result||selectedJob!==job.name)return;context.page=reply;context.records=flatBatchRecords(reply);context.traces=reply.traces;context.summaryHash=reply.response_summary_sha256;const ids=reply.records.map(r=>r.global_initial_id);options('event',primaryOptions(ids,result.records,result.traces));$('page-status').textContent='Batch '+batch+(reply.pagination_kind==='stored_nonzero_events_v1'?' · '+reply.available_record_count+' nonzero-deposit events · '+reply.counts.zero_deposit_primaries+' zero-deposit inputs omitted':ids.length?' · local IDs '+ids.map(id=>id-reply.batch_offset).join(', '):' · no records on this page')+' · '+reply.batch_primary_count+' initial primaries; efficiency denominator unchanged.';$('previous-page').disabled=offset===0&&batch===0;const completed=job.batch_progress?.completed_batch_count??job.batching.batch_count;$('next-page').disabled=reply.next_offset===null&&batch+1>=completed;const choice=prior&&ids.includes(prior.id)?prior:firstSavedWaveform(context.records,context.traces);if(choice)$('event').value=String(choice.id);if(ids.length)showEvent(choice?.groupIndex);else clearSavedSelection('No nonzero deposits on this page. Initial counts and denominator are retained.');eventNavigation();batchArtifacts(job,reply);showResultSummary();if(context.options)configureSpectrum(context);}catch(e){if(generation===pageGeneration&&context===result){$('page-status').textContent=e.message;throw e;}}}
function batchArtifacts(job,page){const entries=['resolved-config.json','run.json',...(['completed','completed_with_native_failures'].includes(job.status)?['COMPLETE.json']:[])].map(file=>({file,stamp:null}));if(job.status?.startsWith('completed')&&result?.job.name===job.name&&result.options?.spectrum_file)entries.push({file:result.options.spectrum_file,stamp:null});for(const stamp of page.artifacts||[])entries.push({file:stamp.file,stamp});artifactSections(job,entries);$('saved-artifacts').append(savedIdentity('Sealed batch identity','SHA256 · '+page.batch_sha256+' · complete raw radiation and original saved traces remain in this batch.'));
}
async function loadBatchPlots(context,id,group,generation){try{const batch=context.page.batch_index,reply=await api('/api/workflow/batch-waveforms?'+new URLSearchParams({name:context.job.name,batch:String(batch),primary:String(id),group:group===null?'none':String(group)}));if(generation!==plotGeneration||context!==result||selectedJob!==context.job.name)return;const original=reply.record,record=primaryRecords(context.records,id).find(r=>savedGroup(r)?.id===group);if(reply.kind!=='local_batch_waveform_v1'||reply.name!==context.job.name||reply.configuration_sha256!==context.job.configuration_sha256||reply.batch_index!==batch||reply.batch_sha256!==context.page.batch_sha256||reply.response_summary_sha256!==context.summaryHash||recordPrimary(original)!==id||original.group_id!==group||original.origin_time_ns!==record?.origin_time_ns||!record?.readout)throw Error('Saved batch waveform and current selection identities differ.');const trace=original.trace,rd=record.readout,charge=reply.charge_input,peak={t:rd.peak_time_ns,v:rd.peak_V};if(!charge||!Array.isArray(charge.time_since_origin_ns)||!Array.isArray(charge.induced_equivalent_energy_keV))throw Error('Exact saved charge samples are unavailable.');const t=charge.time_since_origin_ns,q=charge.induced_equivalent_energy_keV,end=Math.min(rd.readout_end_ns,SavedFocusPlots.focusEnd(t,q));const originalDt=trace.current_bin_end_ns.map((stop,i)=>stop-trace.current_bin_start_ns[i]).find(width=>width>0);const panels=[{title:'Signed native charge · induced equivalent keV',time_ns:t,values:q,full_end_ns:t.at(-1),focus_end_ns:Math.min(t.at(-1),end),note:'Every saved signed native charge sample is retained. The camera focus does not prove complete collection; endpoint and cap flags remain.'},{title:'Original-bin current · nA',time_ns:trace.time_ns,values:trace.raw_native_current_nA||trace.current_nA,bin_start_ns:trace.current_bin_start_ns,bin_end_ns:trace.current_bin_end_ns,full_end_ns:rd.readout_end_ns,focus_end_ns:end,current_from_charge:{time_ns:t,values:q,ionisation_energy_eV:reply.ionisation_energy_eV,time_step_ns:originalDt,readout_end_ns:rd.readout_end_ns},note:'Signed current on every original numerical interval from the complete saved native charge. No smoothing or polarity change; ADC and energy remain unchanged.'},{title:'Analog preamp · V',time_ns:trace.time_ns,values:trace.preamp_V,full_end_ns:rd.readout_end_ns,focus_end_ns:end,note:'Original retained samples; omitted analog samples remain unavailable.'},{title:'Analog shaper · V',time_ns:trace.time_ns,values:trace.shaped_V,full_end_ns:rd.readout_end_ns,focus_end_ns:SavedFocusPlots.shaperEnd(trace.time_ns,trace.shaped_V,peak,rd.readout_end_ns),peak,note:'Gold marker is the exact saved sampled peak. ADC, reconstructed energy and flags remain unchanged.'}];SavedFocusPlots.draw($('plots'),panels,'Time since pulse-group origin · ns');showWaveformStage();$('plots').append(savedIdentity('Saved waveform identity','Sealed batch SHA256 · '+reply.batch_sha256));}catch(e){if(generation===plotGeneration&&context===result)$('plots').replaceChildren(node('p',e.message,'error'));}}
$('load-page').onclick=()=>loadBatchPage().catch(e=>notice(e.message,true));
$('previous-page').onclick=()=>moveSavedPage(-1).catch(e=>notice(e.message,true));
$('next-page').onclick=()=>moveSavedPage(1).catch(e=>notice(e.message,true));
function recordPrimary(r){return r.global_initial_id??r.initial_primary_id??r.event_id;}
function primaryRecords(records,id){return records.filter(r=>recordPrimary(r)===id);}
function primaryOptions(ids,records,traces){return ids.map(id=>({id:String(id),label:String(id)+' · '+primaryHint(primaryRecords(records,id),traces)}));}
function primaryHint(rs,traces){
  // A group row is evidence of a recorded group, never of validated collection
  // or a saved waveform. Unknown/null results must remain distinct from zeros.
  const groups=rs.filter(r=>savedGroup(r)?.id!=null),summary=rs.find(r=>['decay','primary'].includes(r.record_kind));
  const count=new Set(groups.map(r=>savedGroup(r).id)).size;
  if(rs.some(r=>r.zero_deposit===true)&&!count)return 'zero deposition';
  const zero=rs.some(r=>r.zero_ge===true),reported=summary?.pulse_count;
  const parts=[zero?'known zero input':count?count+' group'+(count===1?'':'s'):Number.isInteger(reported)&&reported>=0?reported+' reported group'+(reported===1?'':'s'):'pulse status unknown'];
  const statuses=new Set((count?groups:rs.filter(r=>!['decay','primary'].includes(r.record_kind))).map(r=>{
    if(r.native_error||/native.*fail/.test(r.status||''))return 'native failure';
    const rd=r.readout;
    if(!rd)return 'readout unavailable';
    if(rd.saturated===true||rd.rejection_reason==='saturated')return 'readout saturated';
    if(rd.accepted===false||typeof rd.rejection_reason==='string'&&rd.rejection_reason.length)return 'readout rejected';
    if(rd.accepted===true)return 'readout accepted';
    return 'readout status unknown';
  }));
  if(statuses.size===1)parts.push([...statuses][0]);
  else if(statuses.size>1)parts.push(statuses.has('native failure')?'mixed; native failure':statuses.has('readout saturated')?'mixed readout; saturation':statuses.has('readout unavailable')||statuses.has('readout status unknown')?'readout partly unavailable':'mixed readout');
  if(count&&statuses.size===1&&firstSavedWaveform(rs,traces))parts.push('waveform saved');
  return parts.join(' · ');
}
function firstSavedWaveform(records,traces){const r=records.find(r=>(r.truth_ge_edep_keV??r.deposited_energy_keV)>0&&r.readout&&(r.readout.trace||traces.some(t=>recordPrimary(t)===recordPrimary(r)&&t.group_id===r.group_id)));if(!r)return null;const id=recordPrimary(r);return {id,groupIndex:primaryRecords(records,id).indexOf(r)};}
function metricValue(value){return value==null?'Unavailable':String(value);}
function analysisSelection(r){
  const context=result,job=context?.job;
  if(!r){$('analysis-selection').textContent=job?'Saved run '+job.name+' · no primary selected.':'No saved primary selected.';$('analysis-filter').textContent='Load a saved result page and choose an initial primary to see the matching file filters.';$('analysis-state').textContent='No pulse or readout is inferred without a selected saved record.';return;}
  const global=recordPrimary(r),local=r.local_initial_id??r.event_id??r.initial_primary_id,batch=r.batch_index??context.page?.batch_index,hasGlobal=!!context.page||r.global_initial_id!==undefined,group=savedGroup(r),summary=['decay','primary'].includes(r.record_kind);
  const groupLabel=summary?'primary summary':group?.id===null?'known zero input':group?'pulse group '+group.id:'saved record';
  $('analysis-selection').textContent='Saved run '+job.name+(Number.isInteger(batch)?' · batch '+batch:'')+' · '+(hasGlobal?'global initial ID ':'initial primary ID ')+global+' · local initial ID '+metricValue(local)+' · '+groupLabel+(r.record_kind==='pulse'&&r.origin_time_ns!=null?' · origin '+r.origin_time_ns+' ns':'');
  const idFilter=hasGlobal?'global_initial_id = '+global:Number.isInteger(r.event_id)?'event_id = '+r.event_id+(r.initial_primary_id!==undefined?' (initial_primary_id = '+r.initial_primary_id+' in gamma cases)':''):'initial_primary_id = '+r.initial_primary_id;
  const groupFilter=summary||group?.id===null?'Primary summary or known zero input: group_id is null in scalars; pulse-group files may have no summary row.':group?'In signals/scalars/traces/endpoints rows that carry group_id, filter group_id = '+group.id+'.':'Use the recorded group identity.';
  const rawFilter=Number.isInteger(local)?'Raw LH5: filter evtid = '+local+(Number.isInteger(batch)?' in batch '+batch+'’s transport/truth.lh5':' in transport/truth.lh5')+'. '+(hasGlobal?'Do not use global initial ID '+global+' as raw evtid. ':''):'Raw LH5 local evtid is unavailable for this record. ';
  $('analysis-filter').textContent=rawFilter+'Derived JSONL/CSV: filter '+idFilter+'. '+(context.page?'In scalars.csv and endpoints.csv, decode record_json to read global_initial_id, or use their JSONL versions; signals.csv has this identity column directly. ':'')+groupFilter+' Ledger and response/truth rows represent whole primaries and have no top-level group_id. The raw radiation tables have no charge pulse-group filter. Keep all deposits belonging to the selected primary.';
  $('analysis-state').textContent=r.zero_deposit?'Zero deposition: this primary has no pulse group. No deposition waveform or reconstructed energy is inferred.':r.zero_ge?'Known zero input: only an explicitly saved zero-input response can be shown; no deposition pulse is inferred.':r.native_error||/native.*fail/.test(r.status||'')?'Native transport failed. Truth and identity remain saved; null charge, endpoint or readout values are unknown. Keep any recorded signal sign and the exact failure.':summary?'This is the initial-primary summary. Choose a pulse group to inspect its charge and readout; a summary does not create a pulse.':!r.readout?'Readout is unavailable for this record. Keep null results as unknown and retain signed charge and endpoint flags.':'Use the saved signed signals and readout values. Reconstructed energy uses the independent calibration recorded for this run; it is not the truth deposit energy.';
}
function clearSavedSelection(message='No saved primary selected.'){options('event',[]);options('group',[]);$('event-identity').textContent='';$('event-record').textContent=message;$('result-data').replaceChildren();analysisSelection();resetFeatures();resetAcquisition();}
function showEvent(groupIndex=0){if(!result)return;eventNavigation();$('event-find').value=$('event').value;const id=Number($('event').value),rs=primaryRecords(result.records,id);$('event-record').textContent=JSON.stringify(rs,null,2);options('group',rs.map((r,index)=>({id:String(index),label:r.record_kind==='pulse'?'Pulse group '+r.group_id+' · origin '+r.origin_time_ns+' ns':r.record_kind==='decay'||r.record_kind==='primary'?'Primary summary':r.zero_ge?'Known zero input':'Gamma response · group 0'})));if(Number.isInteger(groupIndex)&&groupIndex>=0&&groupIndex<rs.length)$('group').value=String(groupIndex);showGroup();}
function savedGroup(r){if(r.record_kind==='pulse'&&Number.isInteger(r.group_id))return {id:r.group_id};if(!r.record_kind&&Number.isInteger(r.initial_primary_id)&&typeof r.zero_ge==='boolean')return {id:r.zero_ge?null:0};return null;}
function featureSelection(){
  if(!result)return null;
  const id=Number($('event').value),row=primaryRecords(result.records,id)[Number($('group').value)];
  return row?{context:result,id,group:savedGroup(row)?.id??null,row}:null;
}
function resetFeatures(){featureGeneration++;$('feature-status').textContent='Open this panel to inspect the selected primary’s saved features. No simulation or export starts.';$('feature-content').replaceChildren();}
function featureIdentity(reply,selection){
  const {context,id,group,row}=selection,hash=value=>typeof value==='string'&&/^[0-9a-f]{64}$/.test(value);
  if(reply.kind!=='local_saved_psd_features_v1'||reply.name!==context.job.name||reply.configuration_sha256!==context.job.configuration_sha256||reply.primary_id!==id||reply.group_id!==group||typeof reply.available!=='boolean')throw Error('Saved feature and current selection identities differ.');
  if(!reply.available){if(reply.profile_sha256!==null||reply.bundle_sha256!==null)throw Error('Unavailable feature bundle has an unexpected identity.');return reply;}
  const record=reply.record;
  if(!hash(reply.profile_sha256)||!hash(reply.bundle_sha256)||reply.provenance?.profile_sha256!==reply.profile_sha256||reply.profile?.kind!=='saved_waveform_psd_profile_v1'||reply.profile?.schema_version!==1||record?.global_initial_id!==id||group!==null&&record.group_id!==group||group===null&&!Array.isArray(record.pulse_groups)||typeof record.selection?.valid!=='boolean'||!Array.isArray(record.selection?.reasons))throw Error('Saved feature bundle or original primary/group identity differs.');
  for(const key of ['batch_index','local_initial_id','event_id'])if(row[key]!==undefined&&record[key]!==row[key])throw Error('Saved feature batch or local identity differs.');
  if(group!==null&&row.origin_time_ns!==undefined&&record.origin_time_ns!==row.origin_time_ns)throw Error('Saved feature pulse-group origin differs.');
  if(group!==null&&(!record.features||!record.selection.valid&&Object.values(record.features).some(value=>value!==null)))throw Error('Invalid saved selection contains canonical feature values.');
  const identity=reply.profile_sha256+':'+reply.bundle_sha256;
  if(context.featureBundleIdentity&&context.featureBundleIdentity!==identity)throw Error('Saved feature bundle changed. Reopen the saved result to inspect its verified version.');
  context.featureBundleIdentity=identity;return reply;
}
function featureMetrics(items){const metrics=node('div',undefined,'metrics');for(const [label,value]of items){const span=node('span',label);span.append(node('strong',metricValue(value)));metrics.append(span);}return metrics;}
function featureDetails(label,value){const details=node('details');details.append(node('summary',label),node('pre',JSON.stringify(value,null,2)));return details;}
function renderFeatures(reply,selection){
  const record=reply.record,profile=reply.profile,content=$('feature-content'),valid=record.selection.valid;
  $('feature-status').textContent='Saved primary '+selection.id+(selection.group===null?' · primary summary':' · group '+selection.group)+' · '+(valid?'feature selection valid':'feature selection invalid')+'. Every original primary and selection reason remains saved.';
  content.append(node('p','Selection reasons: '+(record.selection.reasons.length?record.selection.reasons.join(' · '):'none')+'. Readout acceptance does not establish complete collection.','notice'));
  content.append(featureMetrics([['Truth Edep · keV',record.truth_Edep_keV],['Saved calibrated Erec · keV',record.Erec_keV]]));
  if(selection.group===null){
    content.append(node('p',record.pulse_groups.length?'Choose a pulse group above to inspect its A/E, signed current peak, rise crossings and linked deposits. Primary Erec is populated only for one group; energies from multiple groups are not summed.':'This primary has no saved pulse group. Charge features remain unavailable; zero deposits do not create a waveform.','muted'));
  }else{
    const features=record.features,observed=record.observed,topology=record.topology;
    content.append(node('h3','Valid waveform features'),featureMetrics([['A · nA',features.A_nA],['A/E · nA/keV',features.A_over_E_nA_per_keV],['Charge rise 10–90% · ns',features.charge_rise_10_90_ns]]));
    content.append(node('h3',valid?'Observed signed waveform measurements':'Provisional observed signed waveform measurements'),node('p',valid?'These measurements use the saved full-resolution charge waveform.':'These observed candidates describe the saved waveform despite an invalid selection. They do not establish completed collection, calibrated charge-collection efficiency or physical resolution.','muted'));
    content.append(featureMetrics([['Filtered current peak · declared polarity · nA',observed?.signed_filtered_current_peak_nA],['Filtered current at peak · original sign · nA',observed?.native_signed_current_at_peak_nA],['Peak since group origin · ns',observed?.peak_time_since_origin_ns],['Signed observed charge change · keV',observed?.signed_charge_change_keV],['Observed rise 10–90% · ns',observed?.charge_rise_10_90_ns]]));
    content.append(node('p','Observed crossings: t10 '+metricValue(observed?.t10_ns)+' ns · t90 '+metricValue(observed?.t90_ns)+' ns · '+metricValue(observed?.sample_count)+' full-resolution samples. Flags: '+(observed===null?'unavailable':observed?.flags?.join(' · ')||'none recorded')+'.','muted'));
    if(topology){content.append(node('h3','Spatial deposition-point proxy'),node('p',metricValue(topology.cluster_count)+' clusters at '+topology.nominal_threshold_mm+' mm · '+topology.proxy_label+'. Sensitivity: '+topology.sensitivity.map(item=>item.threshold_mm+' mm → '+item.cluster_count+' clusters').join(' · ')+'.','notice'),node('p',topology.limitation+' Positive-energy detector-local position_mm points use inclusive Euclidean single-link clustering. This is a spatial-point proxy, not physical single-site/multi-site truth.','muted'));}
    content.append(featureDetails('Linked original deposits · raw rows, energies and positions',record.deposits),featureDetails('Saved endpoint and readout flags',{raw_row_indices:record.raw_row_indices,transport_flags:record.saved_scalar?.transport_flags,endpoints:record.endpoints,readout:record.saved_scalar?.readout,observed}));
  }
  content.append(node('p','Profile '+profile.name+' · signed polarity '+(profile.polarity>0?'+':'')+profile.polarity+' · '+profile.current_filter.width_ns+' ns centered current box average with complete support · analysis '+profile.analysis_window_ns.join('…')+' ns since group origin. Rise uses the first linear upward 10% and 90% crossings of the signed observed charge span in this window. A/E uses the separate-injection calibrated Erec; truth Edep is separate. Display previews are not feature inputs.','muted'));
  content.append(node('p','Saved engineering features only. No acquisition waveform ADC, classifier, experimental agreement or numerical/charge-collection convergence is established.','muted'),featureDetails('Feature profile, exact input/source hashes and recorded settings',{configuration_sha256:reply.configuration_sha256,profile_sha256:reply.profile_sha256,bundle_sha256:reply.bundle_sha256,counts:reply.counts,profile,provenance:reply.provenance}));
}
async function loadFeatures(){
  if($('feature-panel').hidden||!$('feature-panel').open)return;
  const selection=featureSelection(),generation=++featureGeneration;
  $('feature-content').replaceChildren();
  if(!selection){$('feature-status').textContent='No saved primary selected.';return;}
  const {context,id,group}=selection;
  $('feature-status').textContent='Checking saved features for primary '+id+(group===null?' summary':' · group '+group)+'…';
  try{
    const reply=await api('/api/workflow/features?'+new URLSearchParams({name:context.job.name,primary:String(id),...(group===null?{}:{group:String(group)})}));
    if(generation!==featureGeneration||context!==result||selectedJob!==context.job.name||!$('feature-panel').open)return;
    featureIdentity(reply,selection);
    if(!reply.available){$('feature-status').textContent=reply.note;$('feature-panel').hidden=true;$('feature-panel').open=false;$('result-options-status').textContent=reply.note;return;}
    renderFeatures(reply,selection);
  }catch(e){if(generation===featureGeneration&&context===result&&$('feature-panel').open)$('feature-status').textContent=e.message;}
}
$('feature-panel').ontoggle=()=>{if($('feature-panel').open&&!$('feature-panel').hidden)loadFeatures();else resetFeatures();};
function resetAcquisition(){acquisitionGeneration++;$('acquisition-status').textContent='Open this panel to inspect the selected primary’s saved synthetic acquisition. No simulation or export starts.';$('acquisition-content').replaceChildren();}
function acquisitionIdentity(reply,selection){
  const {context,id,group,row}=selection,hash=value=>typeof value==='string'&&/^[0-9a-f]{64}$/.test(value);
  if(reply.kind!=='local_saved_waveform_acquisition_v1'||reply.name!==context.job.name||reply.configuration_sha256!==context.job.configuration_sha256||reply.primary_id!==id||reply.group_id!==group||typeof reply.available!=='boolean')throw Error('Saved acquisition and current selection identities differ.');
  const pins=['profile_sha256','bundle_sha256','source_features_manifest_sha256','source_profile_sha256'];
  if(!reply.available){if(pins.some(key=>reply[key]!==null))throw Error('Unavailable acquisition bundle has an unexpected identity.');return reply;}
  const record=reply.record,profile=reply.profile,provenance=reply.provenance;
  if(!pins.every(key=>hash(reply[key]))||!provenance||['profile_sha256','source_features_manifest_sha256','source_profile_sha256'].some(key=>provenance[key]!==reply[key])||provenance.run_ref!=='.local/runs/'+context.job.name||provenance.source_features_ref!=='.local/psd-features/'+context.job.configuration_sha256+'/bundle'||profile?.kind!=='synthetic_waveform_acquisition_profile_v1'||profile.schema_version!==1||!Array.isArray(reply.calibrations)||record?.global_initial_id!==id||group!==null&&record.group_id!==group||group===null&&!Array.isArray(record.pulse_groups))throw Error('Saved acquisition bundle or source identity differs.');
  if(!Number.isFinite(profile.sampling_rate_Hz)||profile.sampling_rate_Hz<=0||!Number.isInteger(profile.adc?.bits)||profile.adc.bits<1||profile.adc.bits>24||!Number.isFinite(profile.adc.minimum_V)||!Number.isFinite(profile.adc.maximum_V)||profile.adc.minimum_V>=0||profile.adc.maximum_V<=0||!Array.isArray(profile.record_window_ns)||profile.record_window_ns.length!==2||!profile.record_window_ns.every(Number.isFinite)||profile.record_window_ns[1]<=profile.record_window_ns[0]||!Number.isFinite(profile.trigger?.offset_ns)||profile.measurement_polarity!==-1)throw Error('Saved acquisition profile differs from the declared signed bipolar model.');
  for(const key of ['batch_index','local_initial_id','event_id','global_decay_id'])if(row[key]!==undefined&&record[key]!==row[key])throw Error('Saved acquisition batch or local identity differs.');
  if(group!==null&&row.origin_time_ns!==undefined&&record.origin_time_ns!==row.origin_time_ns)throw Error('Saved acquisition pulse-group origin differs.');
  const acquired=group===null?{selection:record.acquisition_selection,acquisition_energy_keV:record.acquisition_energy_keV}:record.acquisition;
  if(!acquired||typeof acquired.selection?.valid!=='boolean'||!Array.isArray(acquired.selection.reasons)||!acquired.selection.valid&&acquired.acquisition_energy_keV!==null||record.selection?.valid===false&&acquired.selection.valid)throw Error('Invalid saved acquisition selection or canonical energy.');
  if(group!==null){
    if(acquired.trace!==null){
      const trace=acquired.trace,keys=['signed_preamp_V','bandwidth_limited_preamp_V','noise_V','noisy_voltage_V','adc_code','adc_center_V'],time=trace?.time_since_origin_ns,maxCode=2**profile.adc?.bits-1;
      if(!Array.isArray(time)||!time.length||!keys.every(key=>Array.isArray(trace[key])&&trace[key].length===time.length))throw Error('Invalid saved acquisition sample arrays.');
      const step=1e9/profile.sampling_rate_Hz;
      for(let i=0;i<time.length;i++)if(!Number.isFinite(time[i])||(i&&Math.abs(time[i]-time[i-1]-step)>Math.max(1e-8,step*1e-8))||!keys.every(key=>Number.isFinite(trace[key][i]))||!Number.isInteger(trace.adc_code[i])||trace.adc_code[i]<0||trace.adc_code[i]>maxCode)throw Error('Invalid saved acquisition sample or ADC code.');
      if(time[0]!==profile.record_window_ns[0]+profile.trigger.offset_ns||time.at(-1)>profile.record_window_ns[1]+profile.trigger.offset_ns||time.at(-1)>acquired.metadata.native_window_end_ns||acquired.metadata.trigger_origin_time_ns!==record.origin_time_ns||acquired.metadata.measurement_polarity!==profile.measurement_polarity)throw Error('Saved acquisition timing or polarity differs.');
    }
    if(!acquired.flags||typeof acquired.flags!=='object'||Array.isArray(acquired.flags)||!Object.values(acquired.flags).every(value=>typeof value==='boolean'))throw Error('Saved acquisition flags are unavailable.');
  }
  const identity=pins.map(key=>reply[key]).join(':');
  if(context.acquisitionBundleIdentity&&context.acquisitionBundleIdentity!==identity)throw Error('Saved acquisition bundle changed. Reopen the saved result to inspect its verified version.');
  if(context.featureBundleIdentity&&context.featureBundleIdentity.split(':')[0]!==reply.source_profile_sha256)throw Error('Saved acquisition source profile differs from the viewed features.');
  context.acquisitionBundleIdentity=identity;return reply;
}
function acquisitionPlot(trace){
  const ns='http://www.w3.org/2000/svg',svg=(tag,attrs={},text)=>{const n=document.createElementNS(ns,tag);for(const [key,value]of Object.entries(attrs))n.setAttribute(key,String(value));if(text!==undefined)n.textContent=text;return n;},time=trace.time_since_origin_ns;
  const series=[['Bandwidth-limited preamp',trace.bandwidth_limited_preamp_V,'#365ca1'],['Noisy ADC input',trace.noisy_voltage_V,'#a26017'],['ADC decoded center · original sign',trace.adc_center_V,'#007b80']];
  let low=0,high=0;for(const[,values]of series)for(const value of values){low=Math.min(low,value);high=Math.max(high,value);}const pad=(high-low)*.08||.001;low-=pad;high+=pad;
  const start=time[0],end=time.at(-1),span=end-start||1,x=v=>82+(v-start)/span*460,y=v=>214-(v-low)/(high-low)*188,figure=node('figure',undefined,'plot'),plot=svg('svg',{viewBox:'0 0 560 260',role:'img','aria-label':'Saved synthetic acquisition signed voltage versus time since pulse-group origin in ns'});
  figure.append(node('figcaption','Saved synthetic waveform ADC · signed voltage in V'),plot);
  for(let k=0;k<=4;k++){const voltage=low+(high-low)*k/4,t=start+span*k/4;plot.append(svg('line',{x1:82,x2:542,y1:y(voltage),y2:y(voltage),stroke:'#d7e3e5'}),svg('text',{x:76,y:y(voltage)+4,'text-anchor':'end'},voltage.toPrecision(3)),svg('text',{x:x(t),y:235,'text-anchor':'middle'},t.toPrecision(3)));}
  plot.append(svg('path',{d:'M82,26V214H542',stroke:'#405963',fill:'none'}),svg('line',{x1:82,x2:542,y1:y(0),y2:y(0),stroke:'#657c83'}),svg('text',{x:312,y:257,'text-anchor':'middle'},'Time since pulse-group origin · ns'),svg('text',{transform:'translate(14 120) rotate(-90)','text-anchor':'middle'},'Signed voltage · V'));
  const legend=node('p',undefined,'muted');
  for(const[label,values,color]of series){const path=svg('path',{d:values.map((v,i)=>(i?'L':'M')+x(time[i])+','+y(v)).join(' '),stroke:color,'stroke-width':1.4,fill:'none','data-series':label});path.append(svg('title',{},label+' · '+values.length+' saved samples'));plot.append(path);const item=node('span','● '+label+'  ');item.style.color=color;legend.append(item);}
  figure.append(legend,node('p',time.length+' saved samples · '+start+'…'+end+' ns. All samples are drawn; lines guide the eye. ADC center voltage retains the original preamp sign.','muted'));return figure;
}
function renderAcquisition(reply,selection){
  const record=reply.record,profile=reply.profile,content=$('acquisition-content'),acquired=selection.group===null?{selection:record.acquisition_selection,acquisition_energy_keV:record.acquisition_energy_keV}:record.acquisition,valid=acquired.selection.valid;
  $('acquisition-status').textContent='Saved primary '+selection.id+(selection.group===null?' · primary summary':' · group '+selection.group)+' · '+(valid?'acquisition selection valid':'acquisition selection invalid')+'. Original event and readout records remain saved.';
  content.append(node('p','Acquisition selection reasons: '+(acquired.selection.reasons.join(' · ')||'none')+'. Original feature selection reasons: '+(record.selection?.reasons?.join(' · ')||'none')+'.','notice'),featureMetrics([['Truth Edep · keV',record.truth_Edep_keV],['Original peak-ADC Erec · keV',record.Erec_keV],['Waveform acquisition energy · keV',acquired.acquisition_energy_keV]]));
  if(selection.group===null){content.append(node('p',record.pulse_groups.length?'Choose a pulse group above to inspect its signed sampled ADC waveform. Multiple group energies are not summed.':'This primary has no pulse group. No acquisition waveform is fabricated; the original zero or failure record remains available.','muted'));}
  else{
    if(acquired.trace===null)content.append(node('p','Acquisition waveform is unavailable. Unknown samples and energies remain null.','muted'));
    else content.append(acquisitionPlot(acquired.trace));
    content.append(node('h3',valid?'Observed acquisition measurements':'Provisional observed acquisition measurements'),node('p',valid?'Observed measurements use the declared waveform acquisition and separate injection calibration.':'These candidates describe the saved sampled signal despite an invalid selection. They do not establish completed collection, calibrated charge-collection efficiency or physical energy resolution.','muted'),featureMetrics([['Observed candidate energy · keV',acquired.observed?.acquisition_energy_keV],['Baseline-subtracted peak · fixed polarity · V',acquired.observed?.peak_adc_excursion_V],['Observed peak since group origin · ns',acquired.observed?.peak_time_since_origin_ns]]),node('p','Acquisition flags: '+(Object.keys(acquired.flags).filter(key=>acquired.flags[key]).join(' · ')||'none')+'. '+(acquired.metadata?'Derived noise seed '+acquired.metadata.derived_noise_seed_uint64+' · calibration batch '+acquired.metadata.calibration_id+'.':'Acquisition seed and calibration are unavailable for this signal.'),'muted'));
    if(acquired.uncertainty)content.append(node('p','Numerical acquisition bounds, conditional on no clipping: quantization excursion ≤ '+metricValue(acquired.uncertainty.quantization_excursion_bound_keV)+' keV; single-sample noise σ '+metricValue(acquired.uncertainty.single_sample_noise_sigma_energy_keV)+' keV; simultaneous '+100*acquired.uncertainty.simultaneous_noise_confidence+'% noise bound '+metricValue(acquired.uncertainty.simultaneous_noise_bound_keV)+' keV. Peak selection may introduce noise winner bias. These are numerical bounds, not physical energy resolution.','muted'));
    content.append(featureDetails('Observed candidates, acquisition flags and source endpoint/readout flags',{observed:acquired.observed,flags:acquired.flags,metadata:acquired.metadata,uncertainty:acquired.uncertainty,endpoints:record.endpoints,original_saved_scalar:record.saved_scalar}),featureDetails('All saved acquisition samples · raw ADC codes and signed voltages',acquired.trace));
  }
  const adc=profile.adc,noise=profile.noise;
  content.append(node('p','Profile '+profile.name+' · '+profile.sampling_rate_Hz/1e6+' MHz sampling ('+1e9/profile.sampling_rate_Hz+' ns) · bipolar ADC '+adc.minimum_V+'…'+adc.maximum_V+' V, '+adc.bits+' bits · '+profile.record_window_ns.join('…')+' ns since group origin, trigger offset '+profile.trigger.offset_ns+' ns. Measurement polarity '+profile.measurement_polarity+' is fixed for this profile; stored voltages retain their original sign. Positive saved charge gives a negative preamp voltage; the fixed polarity converts its baseline-subtracted excursion to the peak estimator.','muted'),node('p','External trigger at the saved pulse-group origin; isolated reset-zero prehistory before that origin is an assumption. Bandwidth is a causal single-pole low-pass approximation at '+profile.bandwidth.cutoff_Hz/1e6+' MHz. Post-filter independent Gaussian voltage noise RMS '+noise.rms_V+' V · root seed '+noise.root_seed_uint64+'. Independent '+profile.calibration.energy_keV+' keV charge injection sets the new gain; event truth Edep never sets gain.','muted'),node('p','Saved synthetic engineering acquisition only. Opening this panel verifies existing data without starting simulation or export. No measured hardware, classifier, experimental agreement or numerical/charge-collection convergence is established.','muted'),featureDetails('Acquisition profile, independent calibrations and exact source hashes',{configuration_sha256:reply.configuration_sha256,profile_sha256:reply.profile_sha256,bundle_sha256:reply.bundle_sha256,source_features_manifest_sha256:reply.source_features_manifest_sha256,source_profile_sha256:reply.source_profile_sha256,counts:reply.counts,profile,calibrations:reply.calibrations,provenance:reply.provenance}));
}
async function loadAcquisition(){
  if($('acquisition-panel').hidden||!$('acquisition-panel').open)return;
  const selection=featureSelection(),generation=++acquisitionGeneration;$('acquisition-content').replaceChildren();
  if(!selection){$('acquisition-status').textContent='No saved primary selected.';return;}
  const {context,id,group}=selection;
  $('acquisition-status').textContent='Checking saved acquisition for primary '+id+(group===null?' summary':' · group '+group)+'…';
  try{
    const reply=await api('/api/workflow/acquisition?'+new URLSearchParams({name:context.job.name,primary:String(id),...(group===null?{}:{group:String(group)})}));
    if(generation!==acquisitionGeneration||context!==result||selectedJob!==context.job.name||!$('acquisition-panel').open)return;
    acquisitionIdentity(reply,selection);if(!reply.available){$('acquisition-status').textContent=reply.note;$('acquisition-panel').hidden=true;$('acquisition-panel').open=false;$('result-options-status').textContent=reply.note;return;}renderAcquisition(reply,selection);
  }catch(e){if(generation===acquisitionGeneration&&context===result&&$('acquisition-panel').open)$('acquisition-status').textContent=e.message;}
}
$('acquisition-panel').ontoggle=()=>{if($('acquisition-panel').open&&!$('acquisition-panel').hidden)loadAcquisition();else resetAcquisition();};
function safeSvg(fragment){if(typeof fragment!=='string'||fragment.includes('<!')||fragment.includes('<?'))throw Error('Unsupported saved SVG.');const parsed=new DOMParser().parseFromString(fragment,'image/svg+xml');if(parsed.doctype||parsed.getElementsByTagName('parsererror').length||parsed.documentElement.localName!=='svg')throw Error('Malformed saved SVG.');const ns='http://www.w3.org/2000/svg',allowed={svg:['role','aria-label','viewbox','xmlns'],path:['d','fill','stroke'],polyline:['points','fill','stroke','stroke-width'],text:['x','y']};function copy(element){const tag=element.localName;if(element.prefix||!allowed[tag]||element.namespaceURI&&element.namespaceURI!==ns)throw Error('Unsupported saved SVG element.');const output=document.createElementNS(ns,tag);for(const a of element.attributes){if(a.prefix||!allowed[tag].includes(a.name.toLowerCase())||a.name==='xmlns'&&a.value!==ns)throw Error('Unsupported saved SVG attribute.');output.setAttribute(a.name,a.value);}for(const child of element.childNodes){if(child.nodeType===1)output.append(copy(child));else if(child.nodeType===3)output.append(document.createTextNode(child.nodeValue));else throw Error('Unsupported saved SVG node.');}return output;}return copy(parsed.documentElement);}
async function loadPlots(context,id,group,generation){
  if(context.page)return loadBatchPlots(context,id,group,generation);
  try{
    const reply=await api('/api/workflow-file/focus?'+new URLSearchParams({name:context.job.name,primary:String(id),group:group===null?'none':String(group)}));
    if(generation!==plotGeneration||context!==result||selectedJob!==context.job.name)return;
    if(reply.kind!=='saved_focus_projection_v1'||reply.name!==context.job.name||reply.configuration_sha256!==context.job.configuration_sha256||reply.primary_id!==id||reply.group_id!==group||reply.summary_sha256!==context.summaryHash||reply.panels?.length!==4)throw Error('Saved waveform and current selection identities differ.');
    const record=primaryRecords(context.records,id).find(r=>savedGroup(r)?.id===group);
    if(record?.record_kind==='pulse'&&(reply.global_decay_id!==record.global_decay_id||reply.origin_time_ns!==record.origin_time_ns))throw Error('Saved pulse-group origin differs.');
    const hashes=[reply.sidecar_manifest_sha256,reply.sidecar_data_sha256];
    if(!hashes.every(h=>h===null)&&!hashes.every(h=>typeof h==='string'&&/^[0-9a-f]{64}$/.test(h)))throw Error('Incomplete display derivative binding.');
    const peak=reply.panels[3].peak;if(!peak||!Object.is(peak.t,record.readout.peak_time_ns)||!Object.is(peak.v,record.readout.peak_V))throw Error('Original sampled peak changed.');
    SavedFocusPlots.draw($('plots'),reply.panels,reply.clock);showWaveformStage();
    const original=node('button','Download original saved plots');original.onclick=()=>download(context.job.name,'response/summary.html').catch(e=>notice(e.message,true));
    $('plots').append(original,node('p',reply.notes.join(' '),'muted'),savedIdentity('Saved waveform identity','Original artifact SHA256 · '+reply.summary_sha256+(hashes[0]?' · display derivative '+hashes[0]:'')));
  }catch(e){if(generation===plotGeneration&&context===result)$('plots').replaceChildren(node('p',e.message,'error'));}
}
function showGroup(){const generation=++plotGeneration,id=Number($('event').value),rs=result?primaryRecords(result.records,id):[],r=rs[Number($('group').value)],primary=rs.find(r=>['decay','primary'].includes(r.record_kind));if(!r){clearSavedSelection('No records for this primary.');$('plots').replaceChildren();return;}analysisSelection(r);$('event-identity').textContent='Initial primary '+id+(r.record_kind==='pulse'?' · pulse group '+r.group_id+' · origin '+r.origin_time_ns+' ns':primary?' · primary summary · '+primary.pulse_count+' pulse groups':r.zero_ge?' · known zero input':' · gamma response group 0');$('result-data').replaceChildren();const edep=r.truth_ge_edep_keV??r.deposited_energy_keV,charge=r.final_induced_keV??(r.zero_deposit?0:null),rec=r.readout?.reconstructed_energy_keV,metrics=node('div',undefined,'metrics');for(const [label,value]of [['Truth Edep · keV',edep],['Induced equivalent · keV',charge],['Readout equivalent energy · keV',rec]]){const span=node('span',label);span.append(node('strong',metricValue(value)));metrics.append(span);} $('result-data').append(metrics,node('p',r.status||r.rejection_reason||(r.zero_deposit?'True zero deposition · no pulse group':r.record_kind==='pulse'?'Recorded pulse group':'Recorded primary')));const group=savedGroup(r),hasTrace=group&&r.readout&&(r.readout.trace||result.traces.some(t=>(t.global_initial_id??t.event_id)===id&&t.group_id===group.id));$('plots').replaceChildren(node('p',hasTrace?'Loading original saved waveforms…':r.zero_deposit?'No pulse waveform for this zero-deposit primary.':'No saved waveform for this record. Pulse groups retain their scalar results.','muted'));if(hasTrace)loadPlots(result,id,group.id,generation);resetFeatures();if($('feature-panel').open&&!$('feature-panel').hidden)loadFeatures();resetAcquisition();if($('acquisition-panel').open&&!$('acquisition-panel').hidden)loadAcquisition();}
function eventNavigation(){
  const ids=[...$('event').children].map(option=>Number(option.value));
  const index=ids.indexOf(Number($('event').value)),page=result?.page;
  const completed=result?.job.batch_progress?.completed_batch_count??result?.job.batching?.batch_count??0;
  const priorPage=page&&(page.offset>0||page.batch_index>0);
  const laterPage=page&&(page.next_offset!==null||page.batch_index+1<completed);
  $('event-previous').disabled=index<=0&&!priorPage;
  $('event-next').disabled=(index<0||index===ids.length-1)&&!laterPage;
}
async function findSavedEvent(){
  const context=result,generation=++eventFindGeneration;
  if(!context)return;
  let id;
  try{id=exactInteger($('event-find').value.trim(),'Original event ID',false);}
  catch(e){$('event-find-status').textContent=e.message;return;}
  if(id>=context.job.selection.primary_count){
    $('event-find-status').textContent='Event IDs for this run range from 0 to '+(context.job.selection.primary_count-1)+'.';
    return;
  }
  $('event-find-button').disabled=true;
  $('event-find-status').textContent='Finding original event '+id+'…';
  try{
    if(!primaryRecords(context.records,id).length&&context.job.execution_contract==='serial_batches_v3'){
      const batch=Math.floor(id/context.job.batching.batch_cap);
      const completed=context.job.batch_progress?.completed_batch_count??context.job.batching.batch_count;
      if(batch>=completed)throw Error('This event belongs to a batch that is not complete. Open a completed event or resume the run.');
      let low=0,high=null;
      while(high===null||low<=high){
        const page=high===null?0:Math.floor((low+high)/2),offset=page*100;
        const response=await api('/api/workflow/events?'+new URLSearchParams({
          name:context.job.name,batch:String(batch),offset:String(offset),limit:'100'
        }));
        const reply=pageIdentity(response,context.job,batch,offset);
        if(generation!==eventFindGeneration||context!==result||selectedJob!==context.job.name)return;
        const ids=reply.records.map(row=>row.global_initial_id);
        if(ids.includes(id)){
          $('batch-index').value=String(batch);
          $('page-offset').value=String(offset);
          await loadBatchPage({id,groupIndex:0},reply);
          break;
        }
        if(!ids.length||id>=ids[0]&&id<=ids.at(-1))break;
        if(high===null)high=Math.ceil(reply.available_record_count/100)-1;
        if(id>ids.at(-1))low=page+1;
        else high=page-1;
      }
    }
    if(generation!==eventFindGeneration||context!==result||selectedJob!==context.job.name)return;
    const records=primaryRecords(context.records,id);
    if(!records.length||records.some(record=>record.zero_deposit===true||record.zero_ge===true)){
      throw Error('Event '+id+' has no saved nonzero-deposit record. Initial and zero-deposition counts remain in Overview.');
    }
    $('event').value=String(id);
    const choice=firstSavedWaveform(records,context.traces);
    showEvent(choice?.groupIndex??0);
    showResultTab('events');
    $('event-find-status').textContent='Showing original event '+id+'.';
  }catch(e){
    if(generation===eventFindGeneration&&context===result)$('event-find-status').textContent=e.message;
  }finally{
    if(generation===eventFindGeneration)$('event-find-button').disabled=false;
  }
}
async function moveSavedPage(direction){
  ++eventFindGeneration;
  $('event-find-button').disabled=false;
  const context=result;
  if(!context?.page)return;
  const page=context.page,crossedBack=direction<0&&page.offset===0;
  let batch=page.batch_index,offset=direction<0?Math.max(0,page.offset-100):page.next_offset;
  if(crossedBack){batch--;offset=0;}
  else if(direction>0&&offset===null){batch++;offset=0;}
  const completed=context.job.batch_progress?.completed_batch_count??context.job.batching.batch_count;
  while(batch>=0&&batch<completed){
    $('batch-index').value=String(batch);
    $('page-offset').value=String(offset);
    await loadBatchPage();
    if(context!==result)return;
    if(crossedBack&&offset===0&&context.page.available_record_count>100){
      offset=Math.floor((context.page.available_record_count-1)/100)*100;
      $('page-offset').value=String(offset);
      await loadBatchPage();
      if(context!==result)return;
    }
    if(context.page.records.length)return;
    batch+=direction;offset=0;
  }
}
async function moveSavedEvent(direction){
  ++eventFindGeneration;
  $('event-find-button').disabled=false;
  const context=result;
  if(!context)return;
  const ids=[...$('event').children].map(option=>Number(option.value));
  const index=ids.indexOf(Number($('event').value)),next=ids[index+direction];
  if(next!==undefined){
    $('event').value=String(next);
    showEvent(firstSavedWaveform(primaryRecords(context.records,next),context.traces)?.groupIndex??0);
    return;
  }
  await moveSavedPage(direction);
  if(context!==result)return;
  const available=[...$('event').children];
  if(available.length){
    $('event').value=available[direction<0?available.length-1:0].value;
    const id=Number($('event').value);
    showEvent(firstSavedWaveform(primaryRecords(context.records,id),context.traces)?.groupIndex??0);
  }
}
$('event').onchange=()=>{++eventFindGeneration;$('event-find-button').disabled=false;showEvent();};
$('event-find-button').onclick=()=>findSavedEvent();
$('event-find').onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();void findSavedEvent();}};
$('event-previous').onclick=()=>moveSavedEvent(-1).catch(e=>notice(e.message,true));
$('event-next').onclick=()=>moveSavedEvent(1).catch(e=>notice(e.message,true));
$('group').onchange=showGroup;
$('setup').onclick=checkPrerequisites;
$('check').onclick=async()=>{if(busy||active||!executableSelection())return;const version=selectionVersion,button=$('check'),focused=document.activeElement===button;busy=true;checked=null;showPose();controls();try{const submitted=config(),serialized=JSON.stringify(submitted),batched=batchSelection(),gegi=gegiSelection();const reply=await api(gegi?'/api/workflow/check-gegi':batched?'/api/workflow/check-batches':'/api/workflow/check',batched?{request:batchRequest(submitted)}:{config:submitted});if(version!==selectionVersion||JSON.stringify(config())!==serialized){notice('Selection changed while Check was pending. Check the current setup.');return;}if(gegi&&(reply.kind!=='local_gegi_workflow_v1'||reply.status!=='checked_configuration'||typeof reply.check_id!=='string'))throw Error('The GeGI configuration is unavailable.');if(batched&&(reply.kind!=='local_scenario_batch_execution_v3'||reply.execution_enabled!==true||typeof reply.check_id!=='string'))throw Error('The batch plan is unavailable.');checked=reply;$('checked-plan').textContent=JSON.stringify(checked.resolved,null,2);showPose(checked.resolved);notice(gegi?'GeGI configuration checked. Run records the selected source, all readout channels and signal-based imaging.':batched?'Exact count checked: '+submitted.primary_count+' initial primaries in '+checked.resolved.batching.batch_count+' serial batches. Run uses this checked plan.':'Gamma configuration checked. Run uses its checked energy, source anchor and 20-primary settings.',false,true);}catch(e){if(version===selectionVersion){checked=null;notice(e.message,true);}}finally{busy=false;controls();if(focused&&button.isConnected&&!button.disabled&&document.activeElement===document.body)button.focus({preventScroll:true});}};
$('start').onclick=async()=>{
  if(busy||active||!executableSelection())return;
  const version=selectionVersion;
  if(!checked)await $('check').onclick();
  if(version!==selectionVersion||busy||active||!checked||checked.execution_enabled===false||!executableSelection())return;
  busy=true;controls();
  try{
    const job=await api('/api/workflow/start',{check_id:checked.check_id});
    showRun(job);
    checked=null;
    openRunDetail();
    showRunStatusNotice(job);
    await poll();
    if($('name').value===job.name){$('name').value=uniqueRunName();invalidate();}
  }catch(e){
    checked=null;notice(e.message,true);
  }finally{
    busy=false;controls();
  }
};
$('save').onclick=()=>{if(busy||active||!executableSelection())return;try{const blob=new Blob([JSON.stringify(batchSelection()?batchRequest(config()):config(),null,2)+'\n'],{type:'application/json'}),url=URL.createObjectURL(blob),a=node('a');a.href=url;a.download='gesignal-configuration.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(e){notice(e.message,true);}};
function importedConfig(c,batched=false){if(c?.source==='gegi_mono_gamma_v1'||c?.cryostat==='gegi_cryostat_v1'||c?.detector==='GeGI_3D')return importedGeGIConfig(c,batched);const fields=['name','cryostat','detector','source','pose','primary_count','seed','threads','electronics'];for(const key of ['angle_deg','gamma_energy_keV'])if(c&&Object.hasOwn(c,key))fields.push(key);if(!c||Array.isArray(c)||Object.keys(c).sort().join()!=fields.sort().join()||!c.electronics||Object.keys(c.electronics).sort().join()!=[...catalog.electronics_keys].sort().join())throw Error('Configuration fields do not match this application.');const source=catalog.sources.find(s=>s.id===c.source),detector=catalog.detectors.find(d=>d.id===c.detector),gamma=gammaCapability(source);if(!source||source.available===false||!catalog.cryostats.some(x=>x.id===c.cryostat&&x.available)||!detector?.available||!detectorFits(detector,c.cryostat)||detector.sources&&!detector.sources.includes(c.source)||!(gamma?gamma.source_poses.includes(c.pose):source.pose===c.pose)||(batched?!Number.isSafeInteger(c.primary_count)||c.primary_count<1||source.id==='mono_gamma_662_axis_v1':!source.counts.includes(c.primary_count))||![1,2].includes(c.threads)||!Number.isInteger(c.seed)||c.seed<1||c.seed>2147483646||typeof c.name!=='string'||(!batched&&source.fixed_seed!=null&&c.seed!==source.fixed_seed))throw Error('The imported setup is unavailable. No selection was replaced.');const hasGammaEnergy=Object.hasOwn(c,'gamma_energy_keV'),energy=hasGammaEnergy?c.gamma_energy_keV:gamma?.energy_keV.default;if(hasGammaEnergy&&(!gamma||batched)||gamma&&(typeof energy!=='number'||!Number.isFinite(energy)||energy<=0))throw Error('The imported gamma energy is unavailable. Use a finite positive number in keV for a supported gamma source. No selection was replaced.');const angle=Object.hasOwn(c,'angle_deg')?c.angle_deg:0,capability=angleCapability(source);if(typeof angle!=='number'||!Number.isFinite(angle)||(capability?angle<capability.min_deg||angle>capability.max_deg:angle!==0))throw Error('The imported source angle is unavailable. No selection was replaced.');for(const key of catalog.electronics_keys){const value=c.electronics[key];if(key==='peak_policy'?typeof value!=='string':key.startsWith('peak_gate_')?value!==null&&(typeof value!=='number'||!Number.isFinite(value)):typeof value!=='number'||!Number.isFinite(value))throw Error('Imported electronics values have invalid types.');}if((c.electronics.peak_gate_start_ns===null)!==(c.electronics.peak_gate_end_ns===null))throw Error('A peak gate requires both boundaries.');const normalized={...c};if(angle===0)delete normalized.angle_deg;if(gamma)normalized.gamma_energy_keV=energy;return normalized;}
function importedRequest(value){if(value?.kind==='local_scenario_batch_request_v2'){if(Object.keys(value).sort().join()!=='kind,schema_version,selection'||value.schema_version!==2)throw Error('Batch request fields do not match this application.');return importedConfig(value.selection,true);}return importedConfig(value);}
function applyConfiguration(selection){
  $('cryostat').value=selection.cryostat;
  options('detector',detectorItems(),true);
  $('detector').value=selection.detector;
  $('source').value=selection.source;
  detectorChanged();
  for(const id of ['name','threads','seed'])$(id).value=String(selection[id]);
  $('count').value=String(selection.primary_count);
  $('pose').value=selection.pose;
  $('angle-deg').value=String(selection.angle_deg??0);
  $('gamma-energy-keV').value=String(selection.gamma_energy_keV??662);
  if(selection.source_position_mm){
    for(const [index,axis]of ['x','y','z'].entries())$('gegi-source-'+axis).value=String(selection.source_position_mm[index]);
  }
  for(const key of catalog.electronics_keys)$('setting-'+key).value=selection.electronics[key]??'';
  $('use-peak-gate').checked=selection.electronics.peak_gate_start_ns!==null;
  gateFields();invalidate();
}
function copyAsNewRun(job){
  const selection=importedConfig(job.selection,job.execution_contract==='serial_batches_v3');
  applyConfiguration({...selection,name:uniqueRunName(job.name+'-copy')});
  showTask('standard');showPage('new');
  notice('Copied '+job.name+' with its saved source, seed and electronics. Start simulation when ready.');
}
$('load').onclick=()=>{if(!busy&&!active)$('import').click();};
$('import').onchange=async()=>{
  const generation=++importGeneration,version=selectionVersion;
  try{
    if(busy||active)throw Error('Wait for the current action before loading a configuration.');
    const file=$('import').files[0];
    if(!file||file.size>65536)throw Error('Choose a configuration JSON under 64 KiB.');
    const selection=importedRequest(JSON.parse(await file.text()));
    if(generation!==importGeneration||version!==selectionVersion||busy||active){
      throw Error('Selection or activity changed while loading. Choose the configuration file again.');
    }
    applyConfiguration(selection);
    showTask('standard');showPage('new');
    notice('Configuration loaded.');
  }catch(e){
    if(generation===importGeneration)notice(e.message,true);
  }finally{
    if(generation===importGeneration)$('import').value='';
  }
};
for(const button of document.querySelectorAll('[data-nav]')){
  button.onclick=()=>{
    if($('notice').className!=='notice error')notice('');
    if(button.dataset.nav==='runs'){openRunList();void refreshCandidateRuns();}
    else showPage(button.dataset.nav);
  };
}
for(const button of document.querySelectorAll('[data-task-choice]')){
  button.onclick=()=>{
    if($('notice').className!=='notice error')notice('');
    showTask(button.dataset.taskChoice);
  };
}
for(const button of document.querySelectorAll('[data-result-tab]')){
  button.onclick=()=>showResultTab(button.dataset.resultTab);
  button.onkeydown=event=>{
    const tabs=[...document.querySelectorAll('[data-result-tab]')],index=tabs.indexOf(button);
    let next;
    if(event.key==='ArrowRight')next=(index+1)%tabs.length;
    else if(event.key==='ArrowLeft')next=(index+tabs.length-1)%tabs.length;
    else if(event.key==='Home')next=0;
    else if(event.key==='End')next=tabs.length-1;
    else return;
    event.preventDefault();
    showResultTab(tabs[next].dataset.resultTab);
    tabs[next].focus();
  };
}
for(const button of document.querySelectorAll('[data-waveform-stage]'))button.onclick=()=>showWaveformStage(button.dataset.waveformStage);
$('browse-catalog').onchange=cryostatChanged;
$('setup-required-help').onclick=()=>{
  openPrerequisites();
  return checkPrerequisites();
};
$('help-open-setup').onclick=openPrerequisites;
$('run-list-back').onclick=openRunList;
$('open-saved-analysis').onclick=()=>{
  showPage('runs');
  $('run-list-panel').hidden=true;
  $('run-detail').hidden=true;
  $('saved-analysis').hidden=false;
  void refreshSavedGeGI();
};
$('saved-analysis-back').onclick=openRunList;
$('trash-refresh').onclick=refreshTrash;
$('trash-empty').onclick=emptyRunTrash;
$('run-trash').ontoggle=()=>{if($('run-trash').open&&!trashBusy)void refreshTrash();};
showPage('new');showTask('standard');showResultTab('overview');showWaveformStage();
void checkPrerequisites();
(async()=>{try{catalog=await api('/api/workflow/catalog');options('cryostat',catalog.cryostats);electronics();$('numerics').textContent=catalog.numerics;$('setup-limit').textContent=catalog.setup_limit||'';selectDetector('AK02');stageList();for(const id of ['pose','angle-deg','gamma-energy-keV','gegi-source-x','gegi-source-y','gegi-source-z','count','seed','threads','name'])$(id).addEventListener('input',invalidate);$('cryostat').onchange=cryostatChanged;$('detector').onchange=detectorChanged;$('source').onchange=sourceChanged;await poll();$('name').value=uniqueRunName();invalidate();void estimateCandidateStorage();setInterval(poll,2500);}catch(e){notice(e.message,true);$('check').disabled=true;}})();
