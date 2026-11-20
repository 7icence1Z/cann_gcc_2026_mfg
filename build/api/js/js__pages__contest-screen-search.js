export function normalizeProblemRankingSearch(value) {
  return String(value ?? '').trim().slice(0, 100);
}

export function problemRankingSearchForTab(tab, value) {
  return String(tab || '') === 'total'
    ? ''
    : normalizeProblemRankingSearch(value);
}

export function buildContestScreenLocationUrl(locationHref, tab, query) {
  const url = new URL(String(locationHref));
  url.searchParams.set('tab', String(tab || ''));
  const normalizedQuery = problemRankingSearchForTab(tab, query);
  if (normalizedQuery) url.searchParams.set('q', normalizedQuery);
  else url.searchParams.delete('q');
  return url.toString();
}

export function buildProblemRankingRequestPath(problemId, page, size, query) {
  const normalizedPage = Math.max(1, Math.trunc(Number(page) || 1));
  const normalizedSize = Math.min(100, Math.max(1, Math.trunc(Number(size) || 20)));
  const params = new URLSearchParams({
    page: String(normalizedPage),
    size: String(normalizedSize)
  });
  const normalizedQuery = normalizeProblemRankingSearch(query);
  if (normalizedQuery) params.set('q', normalizedQuery);
  return `/api/problems/${encodeURIComponent(String(problemId || ''))}/ranking?${params.toString()}`;
}

export function buildProblemRankingPageQuery(baseQuery, page, size, query) {
  const { q: _discardedQuery, ...base } = baseQuery || {};
  const result = {
    ...base,
    page: Math.max(1, Math.trunc(Number(page) || 1)),
    size: Math.min(100, Math.max(1, Math.trunc(Number(size) || 20)))
  };
  const normalizedQuery = normalizeProblemRankingSearch(query);
  if (normalizedQuery) result.q = normalizedQuery;
  return result;
}

export function problemRankingDisplayRank(itemRank, index, current, size) {
  const globalRank = Number(itemRank);
  if (Number.isFinite(globalRank) && globalRank > 0) return Math.trunc(globalRank);
  const page = Math.max(1, Math.trunc(Number(current) || 1));
  const pageSize = Math.max(1, Math.trunc(Number(size) || 20));
  const rowIndex = Math.max(0, Math.trunc(Number(index) || 0));
  return (page - 1) * pageSize + rowIndex + 1;
}

export function problemRankingEmptyMessage(query) {
  return normalizeProblemRankingSearch(query)
    ? '未找到匹配的排行榜记录'
    : '暂无排行数据';
}

export function problemRankingSubmitterLabel(mode) {
  return mode === 'best' ? '最优提交者' : '最新提交者';
}
