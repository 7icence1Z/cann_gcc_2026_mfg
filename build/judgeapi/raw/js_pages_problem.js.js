import foundation from '../foundation.js';
import { createProblemDetailPages } from './problem/detail.js';
import { createProblemEditorPages } from './problem/editor.js';
import { createProblemSubmissionPages } from './problem/submission.js';
import { createProblemTheoryPages } from './problem/theory.js';

export function createProblemPages(extraDeps = {}) {
  const deps = { ...foundation, ...extraDeps };

  return {
    ...createProblemDetailPages(deps),
    ...createProblemEditorPages(deps),
    ...createProblemSubmissionPages(deps),
    ...createProblemTheoryPages(deps)
  };
}
