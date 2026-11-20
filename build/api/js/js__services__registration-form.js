const fieldTypes = [['text','单行文本'],['textarea','多行文本'],['single_select','单选'],['multi_select','多选'],['email','邮箱'],['phone','电话']];
export const registrationTemplates = {
  personal: [{key:'name',label:'姓名',type:'text',scope:'member',required:true},{key:'email',label:'联系邮箱',type:'email',scope:'member'}],
  course: [{key:'name',label:'姓名',type:'text',scope:'member',required:true},{key:'school',label:'学校',type:'text',scope:'member',required:true},{key:'class',label:'学院班级',type:'text',scope:'member'},{key:'student_id',label:'学号',type:'text',scope:'member',required:true}],
  team: [{key:'name',label:'姓名',type:'text',scope:'member',required:true},{key:'school',label:'学校／单位',type:'text',scope:'member'},{key:'email',label:'联系邮箱',type:'email',scope:'member'},{key:'note',label:'队伍说明',type:'textarea',scope:'application'}]
};
const localDate = value => {
  if(!value)return '';
  const d=new Date(value);return Number.isFinite(d.getTime())?new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16):'';
};
export function renderAnswerFields(fields,scope,answers={},escape) {
  return (fields||[]).filter(f=>f.scope===scope).map(f=>{
    const name=`${scope}:${f.key}`, controlId=`registration-${scope}-${f.key}`, value=answers[f.key], required=f.required?' *':'';
    let input='';
    if(f.type==='multi_select') input=(f.options||[]).map(v=>`<label class="registration-choice"><input type="checkbox" name="${escape(name)}" value="${escape(v)}" ${(Array.isArray(value)?value:[]).includes(v)?'checked':''}>${escape(v)}</label>`).join(' ');
    else if(f.type==='single_select')input=`<select class="select" id="${escape(controlId)}" name="${escape(name)}"><option value="">请选择</option>${(f.options||[]).map(v=>`<option value="${escape(v)}" ${v===value?'selected':''}>${escape(v)}</option>`).join('')}</select>`;
    else if(f.type==='textarea')input=`<textarea class="textarea" id="${escape(controlId)}" name="${escape(name)}" maxlength="2000">${escape(value||'')}</textarea>`;
    else input=`<input class="field" id="${escape(controlId)}" name="${escape(name)}" type="${f.type==='email'?'email':f.type==='phone'?'tel':'text'}" maxlength="200" value="${escape(value||'')}">`;
    return `<div class="form-group registration-answer-field ${['textarea','multi_select'].includes(f.type)?'registration-field-wide':''}"><label class="form-label" id="${escape(controlId)}-label" ${f.type==='multi_select'?'':`for="${escape(controlId)}"`}>${escape(f.label)}<span class="registration-required">${required}</span></label>${f.type==='multi_select'?`<div class="registration-choices" role="group" aria-labelledby="${escape(controlId)}-label">${input}</div>`:input}${f.description?`<p class="form-hint">${escape(f.description)}</p>`:''}</div>`;
  }).join('');
}
export function collectAnswerFields(form,fields,scope) {
  const data=new FormData(form),result={};
  for(const f of fields.filter(f=>f.scope===scope))result[f.key]=f.type==='multi_select'?data.getAll(`${scope}:${f.key}`):String(data.get(`${scope}:${f.key}`)||'');
  return result;
}
function editorRow(f,escape) {
  return `<div class="registration-editor-field" data-registration-field data-original="${escape(JSON.stringify(f))}">
    <div class="registration-editor-field-heading"><span class="registration-field-number"></span><label class="registration-required-toggle"><input type="checkbox" data-field-required ${f.required?'checked':''}>必填</label><button class="btn registration-icon-button registration-danger" type="button" data-registration-remove aria-label="删除字段" title="删除字段"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 11v6"/><path d="M14 11v6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M3 6h18"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg></button></div>
    <div class="registration-editor-grid">
    <label class="form-label">显示名称<input class="field" data-field-label value="${escape(f.label||'')}"></label>
    <label class="form-label">类型<select class="select" data-field-type>${fieldTypes.map(([v,l])=>`<option value="${v}" ${v===f.type?'selected':''}>${l}</option>`).join('')}</select></label>
    <label class="form-label">填写范围<select class="select" data-field-scope><option value="member" ${f.scope!=='application'?'selected':''}>每位成员本人填写</option><option value="application" ${f.scope==='application'?'selected':''}>申请人／队长统一填写</option></select></label>
    <label class="form-label registration-field-wide">说明<input class="field" data-field-description placeholder="选填" value="${escape(f.description||'')}"></label>
    <label class="form-label registration-field-wide" data-field-options-row ${['single_select','multi_select'].includes(f.type)?'':'hidden'}>选项（每行一个）<textarea class="textarea" data-field-options>${escape((f.options||[]).join('\n'))}</textarea></label></div>
    <details class="registration-advanced"><summary>高级设置：字段标识</summary><label class="form-label">字段标识（字母、数字或下划线）<input class="field" data-field-key value="${escape(f.key||'')}"></label></details></div>`;
}
export function renderRegistrationConfig(contest={},escape) {
  const mode=contest.organization_mode==='team'?'team':'individual';
  const fields=Array.isArray(contest.signup_form_fields)?contest.signup_form_fields:[];
  return `<fieldset class="registration-config" data-registration-config data-existing-mode="${contest._id?escape(mode):''}"><legend>完整站内报名配置</legend>
    <div class="registration-config-basics"><h3>报名规则</h3><p class="form-hint">有正式申请后，报名表结构和队伍人数限制不可修改。</p><div class="registration-config-grid">
    <fieldset class="registration-review-choice"><legend class="form-label">报名是否需要审核</legend><label class="registration-choice"><input type="radio" name="local_signup_review" value="1" ${contest.review_required?'checked':''}>需要审核</label><label class="registration-choice"><input type="radio" name="local_signup_review" value="0" ${contest.review_required?'':'checked'}>无需审核</label></fieldset>
    <label class="form-label">报名开始时间（可选）<input class="field" type="datetime-local" name="local_signup_start" value="${escape(localDate(contest.signup_start_time))}"></label>
    <label class="form-label">报名结束时间<input class="field" type="datetime-local" name="local_signup_end" value="${escape(localDate(contest.signup_end_time||contest.start_time))}"></label>
    </div><div class="registration-team-limits" data-registration-team-limits ${mode==='team'?'':'hidden'}><label class="form-label">最少人数（含队长）<input class="field" type="number" min="1" max="20" name="local_signup_min" value="${Number(contest.team_min_members||1)}"></label>
    <label class="form-label">最多人数（含队长）<input class="field" type="number" min="1" max="20" name="local_signup_max" value="${Number(contest.team_max_members||3)}"></label></div></div>
    <div class="registration-editor-heading"><h3>自定义报名表 <span class="registration-count" data-registration-field-count>${fields.length} / 30</span></h3><label class="form-label">可选模板<select class="select" name="local_signup_template"><option value="">自定义／保留当前字段</option><option value="blank">空白表单</option><option value="personal">通用个人</option><option value="course">课程／校内</option><option value="team">队伍赛事</option></select></label></div>
    <div data-registration-fields>${fields.map(f=>editorRow(f,escape)).join('')}</div><p class="registration-empty-inline" data-registration-fields-empty ${fields.length?'hidden':''}>暂无自定义字段</p>
    <div class="registration-actions"><button class="btn small" type="button" data-registration-add>添加字段</button></div>
    <details class="registration-preview"><summary>报名表预览</summary><div class="registration-field-grid" data-registration-preview></div></details>
  </fieldset>`;
}
function editorFields(form) {
  return [...form.querySelectorAll('[data-registration-field]')].map(row=>{
    const base=JSON.parse(row.dataset.original||'{}'),read=k=>row.querySelector(`[data-field-${k}]`),type=read('type').value;
    const result={...base,key:read('key').value.trim(),label:read('label').value.trim(),type,scope:read('scope').value};
    if(read('required').checked||'required'in base)result.required=read('required').checked;
    if(read('description').value.trim()||'description'in base)result.description=read('description').value.trim();
    if(['single_select','multi_select'].includes(type))result.options=read('options').value.split('\n').map(v=>v.trim()).filter(Boolean);
    else delete result.options;
    return result;
  });
}
export function readLocalRegistrationConfig(form) {
  if(!form.querySelector('[data-registration-config]') || (form.signup_mode&&form.signup_mode.value!=='internal_form') || (form.signup_required&&form.signup_required.value==='0'))return {};
  const mode=form.organization_mode?.value||form.querySelector('[data-registration-config]').dataset.existingMode||'individual';
  return {signup_required:true,signup_mode:'internal_form',signup_url:'',organization_mode:mode,review_required:form.local_signup_review.value==='1',
    signup_form_fields:editorFields(form),...readRegistrationSchedule(form),
    team_min_members:Number(form.local_signup_min.value),team_max_members:Number(form.local_signup_max.value)};
}
export function renderRegistrationSchedule(contest,escape) {
  return `<label class="form-label">报名开始时间（可选）<input class="field" type="datetime-local" name="local_signup_start" value="${escape(localDate(contest.signup_start_time))}"></label><label class="form-label">报名结束时间<input class="field" type="datetime-local" name="local_signup_end" required value="${escape(localDate(contest.signup_end_time))}"></label>`;
}
export function readRegistrationSchedule(form) {
  const start=form.local_signup_start.value,end=form.local_signup_end.value;
  if(!end||!Number.isFinite(new Date(end).getTime()))throw Error('请填写有效的报名结束时间');
  if(start&&!Number.isFinite(new Date(start).getTime()))throw Error('请填写有效的报名开始时间');
  if(start&&new Date(start).getTime()>new Date(end).getTime())throw Error('报名开始时间不能晚于结束时间');
  return {signup_start_time:start?new Date(start).toISOString():null,signup_end_time:new Date(end).toISOString()};
}
export function bindRegistrationConfig(form,{escapeHtml,showToast}={}) {
  const root=form?.querySelector('[data-registration-config]');if(!root)return;
  const list=root.querySelector('[data-registration-fields]');
  const preview=()=>{
    const fields=editorFields(form);
    root.querySelector('[data-registration-field-count]').textContent=`${fields.length} / 30`;
    root.querySelector('[data-registration-fields-empty]').hidden=Boolean(fields.length);
    root.querySelector('[data-registration-team-limits]').hidden=(form.organization_mode?.value||root.dataset.existingMode)!=='team';
    list.querySelectorAll('[data-registration-field]').forEach(row=>{row.querySelector('[data-field-options-row]').hidden=!['single_select','multi_select'].includes(row.querySelector('[data-field-type]').value);});
    root.querySelector('[data-registration-preview]').innerHTML=renderAnswerFields(fields,'application',{},escapeHtml)+renderAnswerFields(fields,'member',{},escapeHtml)||'<p class="registration-empty-inline">暂无自定义字段</p>';
  };
  const toggle=()=>{root.hidden=Boolean((form.signup_mode&&form.signup_mode.value!=='internal_form')||(form.signup_required&&form.signup_required.value==='0'));};
  form.querySelectorAll('[name="signup_mode"], [name="signup_required"]').forEach(el=>el.addEventListener('change',toggle));toggle();
  form.querySelectorAll('[name="organization_mode"]').forEach(el=>el.addEventListener('change',()=>{
    const mode=form.organization_mode.value, external=['huawei_team','gitcode_team'].includes(mode);
    const localRadio=form.querySelector('[name="signup_mode"][value="internal_form"]');
    if(localRadio)localRadio.disabled=external;
    if(external&&form.signup_mode?.value==='internal_form')form.signup_mode.value='internal_info';
    if(mode==='team'&&form.signup_mode){form.signup_mode.value='internal_form';form.signup_required.value='1';}
    form.querySelector('[name="signup_mode"]')?.dispatchEvent(new Event('change',{bubbles:true}));toggle();preview();
  }));
  root.querySelector('[data-registration-add]').addEventListener('click',()=>{if(list.children.length>=30){showToast?.('最多30个字段','error');return;}list.insertAdjacentHTML('beforeend',editorRow({key:`field_${Date.now()}`,label:'新字段',type:'text',scope:'member'},escapeHtml));preview();});
  root.addEventListener('click',e=>{const btn=e.target.closest('[data-registration-remove]');if(btn){btn.closest('[data-registration-field]').remove();preview();}});
  root.addEventListener('input',e=>{if(!e.target.closest('[data-registration-preview]'))preview();});
  form.local_signup_template.addEventListener('change',()=>{const fields=form.local_signup_template.value==='blank'?[]:registrationTemplates[form.local_signup_template.value];if(fields){if(list.children.length&&!window.confirm('加载模板将替换当前字段，是否继续？')){form.local_signup_template.value='';return;}list.innerHTML=fields.map(f=>editorRow(f,escapeHtml)).join('');preview();}});
  preview();
}
