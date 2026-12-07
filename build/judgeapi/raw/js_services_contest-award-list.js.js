// Always check the live publication state on direct links, even with a cached contest.
export async function resolveContestAwardListTab(contest, tab, api) {
  if (contest?.ongoing) return { visible: false, content: '' };
  if (tab !== 'award-list') return { visible: contest?.award_list_enabled === true, content: '' };
  const contestId = contest?._id || contest?.id;
  if (!contestId) return { visible: false, content: '' };
  const result = await api(`/api/contests/${encodeURIComponent(contestId)}/award-list`).catch(() => null);
  const content = result?.enabled === true && typeof result.content === 'string' ? result.content.trim() : '';
  return { visible: Boolean(content), content };
}
