import foundation from '../foundation.js';
import { createGroupAdminContestListPages } from './group-admin/contest-lists.js';
import { createGroupAdminContestDetailPages } from './group-admin/contest-detail.js';
import { createGroupAdminOngoingPages } from './group-admin/ongoing.js';
import { createGroupAdminMemberPages } from './group-admin/members.js';
import { createGroupAdminSettingsPages } from './group-admin/settings.js';
import { createGroupAdminCustomModulePages } from './group-admin/custom-module.js';
import { createGroupAdminProblemBankPages } from './group-admin/problem-bank.js';

export function createGroupAdminPages(extraDeps = {}) {
  const deps = { ...foundation, ...extraDeps };

  return {
    ...createGroupAdminContestListPages(deps),
    ...createGroupAdminContestDetailPages(deps),
    ...createGroupAdminOngoingPages(deps),
    ...createGroupAdminMemberPages(deps),
    ...createGroupAdminSettingsPages(deps),
    ...createGroupAdminCustomModulePages(deps),
    ...createGroupAdminProblemBankPages(deps)
  };
}
