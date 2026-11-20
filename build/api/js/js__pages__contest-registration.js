import foundation from '../foundation.js';
import { renderAnswerFields, collectAnswerFields, renderRegistrationSchedule, readRegistrationSchedule } from '../services/registration-form.js';
import { showConfirm } from './theory-constants.js';

const statuses={draft:'填写中',pending:'待审核',active:'已报名',rejected:'已驳回',cancelled:'已取消',revoked:'资格已撤销'};
export function createContestRegistrationPages(extraDeps={}) {
  const {api,app,state,mustLogin,escapeHtml:esc,hashPath,shellDefault,fmtDate,showToast,navTo,rerenderApp,downloadApiFile,getGroup,contestPath,groupContestScopedPath,preferredToken}= {...foundation,...extraDeps};
  const path=(id,admin=false)=>`/contest/${encodeURIComponent(id)}/registration${admin?'/admin':''}`;
  const button=(action,label,attrs='')=>`<button type="button" class="btn small ${['create','submit','approve','restore'].includes(action)?'primary':['cancel','remove','revoke','reject','leave'].includes(action)?'registration-danger':''}" data-action="${action}" ${attrs}>${label}</button>`;
  const badge=status=>`<span class="registration-badge" data-status="${esc(status||'none')}">${esc(statuses[status]||'未报名')}</span>`;
  const navigation=async(contest,ctx)=>{
    const group=contest.group||(contest.group_id&&getGroup?await getGroup(contest.group_id).catch(()=>null):null);
    const top=['groups','contests','problems'].includes(ctx.query?.from)?ctx.query.from:group&&group.is_public!==true?'groups':'contests';
    const groupRef=group||contest.group_id;
    const destination=top==='groups'&&groupRef&&groupContestScopedPath?groupContestScopedPath(groupRef,contest):contestPath?contestPath(groupRef,contest):`/contest/${ctx.params.contestId}`;
    return {top,href:hashPath(destination)};
  };
  const header=(href,title,admin=false)=>`<header class="registration-header"><a class="registration-back" href="${esc(href)}">返回赛事</a><div class="registration-heading"><div><p class="registration-eyebrow">${admin?'赛事管理':'赛事报名'}</p><h1>${esc(title)}</h1></div><span class="registration-page-label">${admin?'报名管理':'报名中心'}</span></div></header>`;
  async function renderContestRegistration(ctx) {
    if(!state.user){const query=new URLSearchParams();if(ctx.query?.invite)query.set('invite',String(ctx.query.invite));if(['groups','contests','problems'].includes(ctx.query?.from))query.set('from',ctx.query.from);navTo('/auth/login',{returnUrl:path(ctx.params.contestId)+(query.size?`?${query}`:'')});return{html:'',bind(){}};}
    const id=ctx.params.contestId,base=`/api/contests/${id}`;
    const [contest,view]=await Promise.all([api(base),api(`${base}/registration`)]);
    const nav=await navigation(contest,ctx);
    const a=view.application,cfg=view.config||{},u=String(state.user?._id||''),owner=a?.user_id===u;
    const own=a?.members.find(m=>m.user_id===u),fields=a?.form_snapshot||cfg.signup_form_fields||[];
    const open=(!cfg.signup_start_time||Date.now()>=new Date(cfg.signup_start_time).getTime())&&Date.now()<new Date(cfg.signup_end_time).getTime();
    const outdated=a&&['draft','rejected'].includes(a.status)&&a.form_version!==(cfg.signup_form_version||1);
    const editable=a&&open&&!a.locked_at&&['draft','rejected'].includes(a.status)&&own?.confirmed&&!outdated;
    const team=contest.organization_mode==='team';
    let content=`<main class="registration-page" data-registration-page>${header(nav.href,contest.title)}<section class="registration-overview" aria-label="报名概况"><div><span>当前状态</span>${badge(a?.status)}</div><div><span>报名方式</span><strong>${team?'队伍报名':'个人报名'} · ${cfg.review_required?'需审核':'免审核'}</strong></div><div><span>报名截止</span><strong>${fmtDate(cfg.signup_end_time,true)}</strong></div>${team?`<div><span>队伍规模</span><strong>${cfg.team_min_members||1}–${cfg.team_max_members||3} 人</strong></div>`:''}</section><div class="registration-notices">${a?.review_reason?`<p class="registration-notice warning"><strong>审核意见</strong>${esc(a.review_reason)}</p>`:''}${!open?'<p class="registration-notice">当前不在报名时间内，不能新报名或修改。</p>':''}${a?.locked_at?'<p class="registration-notice">已接收本赛事提交，报名信息及成员名单已锁定。</p>':''}`;
    if(outdated)content+=`<div class="registration-notice warning"><p>报名表已更新，${owner?'请重新创建报名草稿。':'等待队长重新创建报名草稿。'}</p>${owner&&open&&!a.locked_at?button('create','重新创建报名草稿'):''}</div>`;
    if(a?.status==='active')content+=`<section class="registration-result" aria-labelledby="registration-result-title"><div class="registration-result-heading"><span class="registration-result-mark" aria-hidden="true">✓</span><div><h2 id="registration-result-title">报名成功</h2><p>${team?'队伍已取得本赛事参赛资格':'你已取得本赛事参赛资格'}</p></div><a class="btn primary" href="${esc(nav.href)}">进入赛事</a></div><dl class="registration-result-meta"><div><dt>${team?'参赛队伍':'参赛者'}</dt><dd>${esc(team?(a.team_name||'未命名队伍'):(own?.nickname||state.user.nickname||'本人'))}</dd></div><div><dt>比赛开始</dt><dd>${contest.start_time?fmtDate(contest.start_time,true):'待公布'}</dd></div><div><dt>比赛结束</dt><dd>${contest.end_time?fmtDate(contest.end_time,true):'待公布'}</dd></div></dl></section>`;
    content+='</div><div class="registration-layout"><div class="registration-main">';
    if(!a&&open||a?.status==='cancelled'&&open) {
      content+=`<section class="registration-section"><h2>${team?'创建新队伍':'填写报名信息'}</h2><div class="registration-actions">${button('create',team?'创建队伍并填写报名':'开始填写报名')}</div></section>`;
      if(team)content+=`<form id="registration-join" class="registration-section"><h2>加入已有队伍</h2><label class="form-label">邀请码或邀请链接<input class="field" name="invite_code" required autocomplete="off" placeholder="粘贴队伍邀请码或邀请链接" value="${esc(String(ctx.query?.invite||''))}"></label><div class="registration-actions"><button class="btn" type="submit">确认加入队伍</button></div></form>`;
    }
    for(const invitation of view.invitations||[])content+=`<section class="registration-section"><h2>队伍邀请：${esc(invitation.team_name)}</h2><p>队长：${esc(invitation.members.find(m=>m.user_id===invitation.user_id)?.nickname||invitation.user_id)}</p><div class="registration-actions">${open?button('accept','接受',`data-signup="${invitation._id}" data-revision="${invitation.revision}"`)+button('decline','拒绝',`data-signup="${invitation._id}" data-revision="${invitation.revision}"`):'报名已截止'}</div></section>`;
    if(a){
      if(editable){
        content+=`<form id="registration-answers" novalidate>${owner&&(team||fields.some(f=>f.scope==='application'))?`<section class="registration-section"><h2>${team?'队伍资料':'申请资料'}</h2><div class="registration-field-grid">${team?`<label class="form-label registration-field-wide">队伍名称<input class="field" name="team_name" maxlength="100" placeholder="填写队伍名称" value="${esc(a.team_name)}"></label>`:''}${renderAnswerFields(fields,'application',a.application_answers,esc)}</div></section>`:''}<section class="registration-section"><h2>我的报名信息</h2><div class="registration-field-grid">${renderAnswerFields(fields,'member',own.answers,esc)||'<p class="registration-empty-inline">本赛事无需填写额外个人信息</p>'}</div></section><div class="registration-submit-bar"><button class="btn" type="submit">保存草稿</button>${owner?button('submit',cfg.review_required?(team?'提交队伍审核':'提交报名审核'):'完成报名'):''}</div></form>`;
      } else if(!outdated&&a.status!=='cancelled') {
        const answers=[...(owner?fields.filter(f=>f.scope==='application').map(f=>({field:f,value:a.application_answers?.[f.key]})):[]),...fields.filter(f=>f.scope==='member').map(f=>({field:f,value:own?.answers?.[f.key]}))];
        content+=`<section class="registration-section"><h2>我的报名信息</h2><dl class="registration-answer-list">${answers.map(({field,value})=>`<div><dt>${esc(field.label)}</dt><dd>${esc(Array.isArray(value)?value.join('、'):value||'未填写')}</dd></div>`).join('')||'<p class="registration-empty-inline">本赛事无需填写额外个人信息</p>'}</dl></section>`;
      }
      const activeManage=a.status==='active'&&owner&&open&&!a.locked_at;
      if(activeManage)content+='<details class="registration-manage"><summary>管理报名</summary><p>撤回或取消后，当前参赛资格将失效。</p>';
      content+='<div class="registration-secondary-actions">';
      if(editable&&!owner)content+=button('leave','退出队伍');
      if(owner&&open&&!a.locked_at&&['active','pending','rejected'].includes(a.status))content+=button('withdraw','撤回并修改（暂时失去参赛资格）');
      if(owner&&open&&!a.locked_at&&!['cancelled','revoked'].includes(a.status))content+=button('cancel','取消报名');
      content+=`</div>${activeManage?'</details>':''}<details class="registration-history"><summary>报名操作记录 <span>${(a.history||[]).length}</span></summary><ul>${(a.history||[]).map(h=>`<li><time>${fmtDate(h.time,true)}</time><span>${esc(({create:'创建报名',save:'保存资料',submit:'提交报名',invite:'生成邀请码',close_invite:'停用邀请码',join:'加入队伍',leave:'退出队伍',remove:'移除成员',approve:'审核通过',reject:'驳回申请',withdraw:'撤回报名',cancel:'取消报名',revoke:'撤销资格',restore:'恢复资格',recreate:'重建报名草稿'})[h.action]||h.action)} ${esc(h.reason||'')}</span></li>`).join('')}</ul></details>`;
    }
    content+='</div><aside class="registration-sidebar">';
    if(a&&team)content+=`<section class="registration-section"><div class="registration-section-heading"><h2>我的队伍</h2><span class="registration-count">${a.members.length} / ${cfg.team_max_members||3}</span></div><h3 class="registration-team-name">${esc(a.team_name||'未命名队伍')}</h3><ul class="registration-roster">${a.members.map(m=>`<li><span class="registration-avatar" aria-hidden="true">${esc(Array.from(m.nickname||'队员')[0])}</span><div class="registration-member"><strong>${esc(m.nickname||m.user_id)}${m.user_id===u?' <small>我</small>':''}</strong><span>${m.user_id===a.user_id?'队长':'队员'} · ${m.confirmed?'已确认':'等待确认'}</span></div>${owner&&editable&&m.user_id!==u?button('remove','移除',`data-member="${m.user_id}"`):''}</li>`).join('')}</ul></section>`;
    if(editable&&owner&&team){
      const code=a.invite_code?`${a._id}.${a.invite_code}`:'',link=code?new URL(hashPath(path(id))+`?invite=${encodeURIComponent(code)}&from=${nav.top}`,window.location.origin).href:'';
      content+=`<section class="registration-section"><h2>邀请队员</h2>${code?[['code','队伍邀请码',code],['link','邀请链接',link]].map(([key,label,value])=>`<label class="form-label" for="registration-invite-${key}">${label}</label><div class="registration-copy-row"><input id="registration-invite-${key}" class="field" readonly value="${esc(value)}"><button type="button" class="btn registration-icon-button" data-copy="registration-invite-${key}" aria-label="复制${label}" title="复制${label}"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg></button></div>`).join(''):''}<div class="registration-actions">${button('invite',code?'重置邀请码':'生成邀请码')}${code?button('close_invite','停用邀请码'):''}</div></section>`;
    }
    content+=`<section class="registration-section registration-rules"><h2>报名须知</h2><dl><div><dt>审核方式</dt><dd>${cfg.review_required?'提交后由赛事管理员审核':'资料完整并提交后生效'}</dd></div>${team?`<div><dt>成员要求</dt><dd>${cfg.team_min_members||1}–${cfg.team_max_members||3} 人，含队长；每人限加入一支队伍。</dd></div>`:''}<div><dt>名单锁定</dt><dd>首次赛事提交被接收后，报名资料和成员名单锁定。</dd></div></dl></section></aside></div></main>`;
    return {html:shellDefault(content,{top:nav.top}),bind(){
      let busy=false;
      app.querySelectorAll('[data-copy]').forEach(el=>el.addEventListener('click',async()=>{
        const input=app.querySelector(`#${el.dataset.copy}`);if(!input)return;
        try{await navigator.clipboard.writeText(input.value);showToast('已复制');}
        catch{input.focus();input.select();showToast('自动复制不可用，已选中内容，请手动复制','error');}
      }));
      const mutate=async(command)=>{
        if(busy)return;busy=true;
        try{const result=await api(`${base}/registration`,{method:'POST',data:{signup_id:a?._id,revision:a?.revision,...command}});showToast('操作成功');if(command.action==='join')navTo(path(id),{from:nav.top});else await rerenderApp();return result;}
        catch(e){showToast(e.message||'报名操作失败，请刷新重试','error');}finally{busy=false;}
      };
      const saveData=()=>{const form=app.querySelector('#registration-answers');return {action:'save',answers:collectAnswerFields(form,fields,'member'),...(owner?{application_answers:collectAnswerFields(form,fields,'application'),...(contest.organization_mode==='team'?{team_name:form.team_name.value}:{})}:{})};};
      app.querySelector('#registration-answers')?.addEventListener('submit',e=>{e.preventDefault();void mutate(saveData());});
      app.querySelector('#registration-join')?.addEventListener('submit',e=>{e.preventDefault();const raw=e.target.invite_code.value.trim(),code=raw.match(/[a-f0-9]{24}\.[A-Za-z0-9_-]{24}/)?.[0];if(!code){showToast('请输入完整的邀请码或邀请链接','error');return;}void mutate({action:'join',code});});
      app.querySelectorAll('[data-registration-page] [data-action]').forEach(el=>el.addEventListener('click',async()=>{
        const action=el.dataset.action;
        if(action==='create'&&outdated&&!window.confirm('重新创建将清空所有成员的旧报名答案，保留队名和成员名单。确认继续？'))return;
        if(action==='submit'){
          if(busy)return;busy=true;
          try{const saved=await api(`${base}/registration`,{method:'POST',data:{signup_id:a._id,revision:a.revision,...saveData()}});await api(`${base}/registration`,{method:'POST',data:{signup_id:a._id,revision:saved.application.revision,action:'submit'}});showToast('报名申请已提交');await rerenderApp();}
          catch(e){showToast(e.message||'提交失败，请刷新后重试','error');await rerenderApp();}finally{busy=false;}return;
        }
        if(action==='withdraw'||action==='cancel'){
          if(busy||el.disabled)return;
          el.disabled=true;
          try{
            const message=action==='withdraw'
              ?'确认撤回报名并修改？报名资料和成员占位将保留，申请返回草稿状态，当前参赛资格失效。修改后需在报名截止前重新提交报名，需审核的赛事还须重新通过审核。'
              :`确认取消报名？当前参赛资格失效，${team?'队伍所有成员':'选手'}的报名占位将释放。报名开放期间可以重新报名，但需要重新填写资料${team?'并重新组队':''}。`;
            if(await showConfirm(message))await mutate({action});
          }finally{el.disabled=false;}
          return;
        }
        if(['leave','remove','close_invite'].includes(action)&&!window.confirm('确认执行此操作？撤回或取消后将暂时失去参赛资格。'))return;
        await mutate({action,...(el.dataset.signup?{signup_id:el.dataset.signup,revision:Number(el.dataset.revision)}:{}),...(el.dataset.member?{member_id:el.dataset.member}:{})});
      }));
    }};
  }
  async function renderContestRegistrationAdmin(ctx,options={}) {
    if(!mustLogin())return{html:'',bind(){}};
    const id=ctx.params.contestId,base=`/api/contests/${id}`,page=Math.max(1,Number(ctx.query?.page)||1),status=String(ctx.query?.status||'');
    const [contest,data]=await Promise.all([options.contest||api(base),api(`${base}/registrations?page=${page}&status=${encodeURIComponent(status)}`)]);
    const nav=options.embedded?null:await navigation(contest,ctx);
    const navigate=options.navigate||(query=>navTo(path(id,true),{...query,from:nav.top}));
    const list=data.list||[];
    const answers=(fields,values={})=>`<dl class="registration-answer-list">${fields.map(f=>`<div><dt>${esc(f.label)}</dt><dd>${esc(Array.isArray(values[f.key])?values[f.key].join('、'):String(values[f.key]??'未填写'))}</dd></div>`).join('')}</dl>`;
    const content=`<div class="registration-admin-panel" data-registration-page>
      <section class="card section is-mb-12">
        <form id="registration-schedule" class="registration-schedule">${renderRegistrationSchedule(contest,esc)}<button class="btn primary" type="submit">保存报名时间</button></form>
        <div class="registration-admin-stats" aria-label="报名统计"><span>报名申请 <strong>${data.counts?.applications||0}</strong> 份</span><span>已通过 <strong>${data.counts?.active||0}</strong> 份</span><span>有效成员 <strong>${data.counts?.members||0}</strong> 人</span></div>
      </section>
      <section class="card section">
      <div class="toolbar"><h3 class="section-title is-mb-0">报名申请</h3><div class="registration-admin-tools"><label class="registration-filter">状态<select class="select" id="registration-status"><option value="">全部状态</option>${Object.entries(statuses).map(([v,l])=>`<option value="${v}" ${v===status?'selected':''}>${l}</option>`).join('')}</select></label>${button('export','导出成员明细')}${button('export-app','导出申请汇总')}</div></div>
      <div class="table-wrap"><table class="table registration-admin-table"><thead><tr><th>${contest.organization_mode==='team'?'队伍':'参赛者'}</th><th>成员</th><th>状态</th><th>更新时间</th><th>操作</th></tr></thead><tbody>${list.map(a=>`<tr><td><strong>${esc(a.team_name||a.members[0]?.nickname||'个人申请')}</strong>${a.review_reason?`<p class="registration-admin-reason">${esc(a.review_reason)}</p>`:''}<details class="registration-application-details"><summary>查看完整报名信息</summary>${answers(a.form_snapshot.filter(f=>f.scope==='application'),a.application_answers)}${a.members.map(m=>`<h4>${esc(m.nickname||m.user_id)} <span>${m.confirmed?'已确认':'等待确认'}</span></h4>${answers(a.form_snapshot.filter(f=>f.scope==='member'),m.answers)}`).join('')}</details></td><td>${a.members.length} 人</td><td>${badge(a.status)}${a.locked_at?'<div class="section-sub">名单已锁定</div>':''}</td><td>${fmtDate(a.update_time,true)}</td><td><div class="registration-actions">${a.status==='pending'?button('approve','通过',`data-id="${a._id}"`)+button('reject','驳回',`data-id="${a._id}"`):''}${a.status==='active'?button('revoke','撤销资格',`data-id="${a._id}"`):''}${a.status==='revoked'?button('restore','恢复资格',`data-id="${a._id}"`):''}${!a.locked_at&&!['cancelled','revoked'].includes(a.status)?button('cancel','取消未使用的报名',`data-id="${a._id}"`):''}${button('repair','重试名单及排名修复',`data-id="${a._id}"`)}</div></td></tr>`).join('')||`<tr><td colspan="5" class="empty">${status?'暂无符合条件的申请':'暂无报名申请'}</td></tr>`}</tbody></table></div>
      <nav class="registration-pagination" aria-label="报名申请分页"><span>共 ${data.total||0} 份申请 · 第 ${page} 页</span><div class="registration-actions">${page>1?button('previous','上一页'):''}${page*30<data.total?button('next','下一页'):''}</div></nav></section></div>`;
    return {html:options.embedded?content:shellDefault(`<main class="page-main">${header(nav.href,contest.title,true)}${content}</main>`,{top:nav.top}),bind(){
      const form=app.querySelector('#registration-schedule');let savingSchedule=false;
      form?.addEventListener('submit',async e=>{
        e.preventDefault();if(savingSchedule)return;
        const submit=form.querySelector('[type="submit"]');savingSchedule=true;if(submit)submit.disabled=true;
        try{
          await api(base,{method:'PUT',data:readRegistrationSchedule(form)});
          state?.contestCache?.delete(id);
          if(preferredToken)state?.contestCache?.delete(preferredToken(contest));
          showToast('报名时间已保存');await rerenderApp();
        }
        catch(err){showToast(err.message||'报名时间保存失败','error');}
        finally{savingSchedule=false;if(submit)submit.disabled=false;}
      });
      app.querySelector('#registration-status')?.addEventListener('change',e=>navigate({status:e.target.value}));
      app.querySelectorAll('[data-registration-page] [data-action]').forEach(el=>el.addEventListener('click',async()=>{
        const action=el.dataset.action;
        if(action==='previous'||action==='next'){navigate({page:page+(action==='next'?1:-1),status});return;}
        if(action==='export'||action==='export-app'){
          try{await downloadApiFile(`${base}/registrations/export`,{query:{layout:action==='export-app'?'application':'member'}});}catch(e){showToast(e.message||'导出失败','error');}return;
        }
        const a=list.find(x=>x._id===el.dataset.id);if(!a||el.disabled)return;
        el.disabled=true;
        try{
          if(action==='cancel'&&!window.confirm('确认取消此报名？已经接收提交的报名不能取消。'))return;
          if(action==='revoke'){
            const team=contest.organization_mode==='team',name=team?(a.team_name||'未命名队伍'):(a.members[0]?.nickname||'该选手');
            if(!await showConfirm(`确认撤销${team?'队伍':'选手'}“${name}”的报名资格？撤销后，${team?'该队伍所有成员':'该选手'}将无法继续参加本赛事，也无法再次报名本赛事，其在本赛事的已有提交和成绩将作废，并更新相关排名。恢复资格需管理员操作，历史成绩不会随资格恢复，请谨慎确认。`))return;
          }
          if(action==='restore'){
            const team=contest.organization_mode==='team',name=team?(a.team_name||'未命名队伍'):(a.members[0]?.nickname||'该选手');
            if(!await showConfirm(`确认恢复${team?'队伍':'选手'}“${name}”的报名资格？恢复后，${team?'该队伍所有已确认成员':'该选手'}重新获得本赛事参赛资格。历史上因撤销资格而作废的提交和成绩仍保持作废。后续提交仍受赛事时间及其他参赛规则约束，已锁定的成员名单继续保持锁定。`))return;
          }
          let reason;if(['reject','revoke','restore'].includes(action)){reason=window.prompt(({revoke:'请填写撤销资格原因',restore:'请填写恢复资格原因'})[action]||'请填写原因');if(!reason?.trim())return;}
          const result=await api(`${base}/registrations/${a._id}`,{method:'POST',data:{action,revision:a.revision,reason}});showToast(result.ranking_pending?'报名状态已更新，部分排名尚待修复，请重试修复':'操作成功');await rerenderApp();
        }catch(e){showToast(e.message||'操作失败','error');}finally{el.disabled=false;}
      }));
    }};
  }
  return {renderContestRegistration,renderContestRegistrationAdmin};
}
