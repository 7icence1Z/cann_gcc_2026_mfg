import foundation from '../foundation.js';
import { createMeSharedTools } from './me/shared.js';
import { createMeProfileShell } from './me/profile-shell.js';
import { createMeHomePages } from './me/home.js';
import { createMeProblemPages } from './me/problems.js';
import { createMeContestPages } from './me/contests.js';
import { createMeGroupPages } from './me/groups.js';
import { createMeSettingsPages } from './me/settings.js';
import { createMeMessagePages } from './me/messages.js';

export function createMePages(extraDeps = {}) {
  const deps = { ...foundation, ...extraDeps };
  const shared = createMeSharedTools(deps);
  // 个人中心外壳（名片 + 答题情况 + 顶部页签）；旧的左侧栏外壳 meShell 已移除
  const profile = createMeProfileShell(deps);
  const pageDeps = { ...deps, ...shared, ...profile };

  return {
    ...createMeHomePages(pageDeps),
    ...createMeProblemPages(pageDeps),
    ...createMeContestPages(pageDeps),
    ...createMeGroupPages(pageDeps),
    ...createMeSettingsPages(pageDeps),
    ...createMeMessagePages(pageDeps)
  };
}
