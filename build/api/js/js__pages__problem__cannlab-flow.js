export async function cannlabRequest(api, path, options = {}) {
  const result = await api(`/api/cannlab${path}`, options);
  return result && typeof result === 'object' && 'data' in result ? result.data : result;
}

export function buildCannlabConnectUrl(config, ide, instanceKey, folder, devStageId, record = {}) {
  if (ide === 'webide') {
    if (!config.webideOrigin) throw new Error('WebIDE 地址尚未配置');
    const url = new URL(`/devdesktop/webide/instance/${encodeURIComponent(instanceKey)}`, config.webideOrigin);
    url.searchParams.set('folder', folder);
    return url.toString();
  }
  if (ide !== 'vscode' || !devStageId) throw new Error('VS Code 连接信息不完整');
  const url = new URL('vscode://atomgit-cloudenv.CANNLabDevSpace/connect');
  if (record.repoUrl) {
    for (const [name, value] of Object.entries({
      repo_url: record.repoUrl, repo_branch: record.repoBranch,
      utm_adplace: record.utmAdplace, utm_source: record.utmSource,
      repo_name: record.repoName, repo_lang: record.repoLang, open_type: record.openType
    })) if (value) url.searchParams.set(name, String(value));
  } else {
    url.searchParams.set('devenv_type', 'CONTAINER');
  }
  url.searchParams.set('devstage_id', String(devStageId));
  url.searchParams.set('folder', folder);
  if (config.vscodeEnv) url.searchParams.set('env', config.vscodeEnv);
  return url.toString();
}

export function cannlabErrorMessage(error) {
  if (error?.payload?.code === 'GITCODE_BIND_REQUIRED') return '尚未绑定 GitCode 账号，请先完成绑定';
  if (error?.payload?.code === 'GITCODE_REAUTH_REQUIRED') return 'GitCode 授权已失效，请重新授权';
  if (error?.payload?.code === 'CANNLAB_INSTANCE_UNAVAILABLE') return '该环境不属于你绑定的 GitCode 账号：请切换为该账号登录 CANNLab，或在“账号设置”改绑其他账号';
  if (error?.payload?.code === 'CANNLAB_PROBLEM_UNAVAILABLE') return '该题目暂未开放环境连接，请联系管理员';
  if (error?.payload?.code === 'CANNLAB_PROBLEM_NOT_FOUND') return '题目不存在或已被删除';
  if (error?.payload?.code === 'CANNLAB_PACKAGE_DENIED') return '题目包下载凭证已失效，请关闭面板后重新连接';
  if (error?.payload?.code === 'CANNLAB_PACKAGE_UNAVAILABLE' || error?.payload?.code === 'CANNLAB_CONFIG_UNAVAILABLE') return 'CANNLab 服务暂时不可用，请稍后重试';
  if (error?.payload?.code === 'CANNLAB_INVALID_PREPARE_REQUEST') return '连接参数有误，请刷新页面后重试';
  if (error?.status === 429) return '操作过于频繁，请稍后重试';
  if (error?.status === 401) return '登录状态已失效，请重新登录';
  if (error?.payload?.code === 'CANNLAB_UPSTREAM_ERROR') return 'CANNLab 服务暂时不可用，请稍后重试';
  // 网络层失败（fetch reject / abort）没有 status/payload，统一友好化，避免透出 "Failed to fetch"
  if (!error?.payload && !error?.status
      && /failed to fetch|networkerror|load failed|network request failed|aborted|timeout/i.test(String(error?.message || ''))) {
    return '网络异常，请重试；若持续，请确认 CANNLab 登录账号与绑定账号一致';
  }
  return error?.message || 'CANNLab 服务暂时不可用，请稍后重试';
}
