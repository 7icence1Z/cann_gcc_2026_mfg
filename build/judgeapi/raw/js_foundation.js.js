import { createCoreShared } from './core/shared.js';
import { createRoutingTools } from './core/routing.js';
import { createServiceTools } from './services/shared.js';
import { createUiTools } from './ui/shared.js';

const core = createCoreShared();
const routing = createRoutingTools(core);
const services = createServiceTools({ ...core, ...routing });
const ui = createUiTools({ ...core, ...routing, ...services });

const foundation = {
  ...core,
  ...routing,
  ...services,
  ...ui
};

export const { configureRoutingRuntime } = routing;
export default foundation;
