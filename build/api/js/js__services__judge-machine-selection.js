const machineId = (machine) => String(machine?._id || '');

const supportsCann = (machine, cannVersion) =>
  Array.isArray(machine?.cann_versions) && machine.cann_versions.includes(String(cannVersion || ''));

export function eligibleMachinesForCann(machines, cannVersion) {
  return (Array.isArray(machines) ? machines : []).filter(
    (machine) => Boolean(machine?.enabled) && supportsCann(machine, cannVersion)
  );
}

export function normalizeMachineSelection(machines, selectedIds, cannVersion) {
  const machineList = Array.isArray(machines) ? machines : [];
  const machineById = new Map(machineList.map((machine) => [machineId(machine), machine]));
  const selected = [];
  const dropped = [];
  let chipType = '';

  for (const rawId of Array.isArray(selectedIds) ? selectedIds : []) {
    const id = String(rawId || '');
    if (!id || selected.includes(id)) continue;
    const machine = machineById.get(id);
    if (!machine) continue;
    if (!machine.enabled) {
      dropped.push({ id, reason: 'disabled' });
      continue;
    }
    if (!supportsCann(machine, cannVersion)) {
      dropped.push({ id, reason: 'cann_incompatible' });
      continue;
    }
    if (chipType && machine.chip_type !== chipType) {
      dropped.push({ id, reason: 'mixed_chip' });
      continue;
    }
    chipType = chipType || String(machine.chip_type || '');
    selected.push(id);
  }

  const disabledIds = machineList
    .filter((machine) =>
      !machine?.enabled
      || !supportsCann(machine, cannVersion)
      || (chipType && machine.chip_type !== chipType)
    )
    .map(machineId);

  return { selectedIds: selected, disabledIds, dropped, chipType: chipType || null };
}

export function toggleMachineSelection(machines, selectedIds, targetId, cannVersion) {
  const target = String(targetId || '');
  const current = Array.isArray(selectedIds) ? selectedIds.map(String) : [];
  const next = current.includes(target)
    ? current.filter((id) => id !== target)
    : [...current, target];
  return normalizeMachineSelection(machines, next, cannVersion);
}

export function inheritCompatibleMachines(machines, inheritedIds, cannVersion) {
  return normalizeMachineSelection(machines, inheritedIds, cannVersion);
}

export function buildProblemMachineSelectionState({
  machines,
  selectedIds,
  cannVersion,
  codeTemplate,
  websiteAdmin,
}) {
  const ordinaryAscend = !['hccl'].includes(String(codeTemplate || ''));
  const visible = Boolean(websiteAdmin && ordinaryAscend);
  if (!visible) {
    return {
      visible: false,
      required: false,
      validationMessage: '',
      selectedIds: [],
      disabledIds: [],
      dropped: [],
      chipType: null,
    };
  }
  const normalized = normalizeMachineSelection(machines, selectedIds, cannVersion);
  return {
    ...normalized,
    visible: true,
    required: normalized.selectedIds.length === 0,
    validationMessage: normalized.selectedIds.length ? '' : '请至少选择一台评测机',
  };
}

export function appendJudgeMachineIds(formData, selectionState) {
  if (!selectionState?.visible || !selectionState.selectedIds?.length) return false;
  formData.append('judge_machine_ids', JSON.stringify(selectionState.selectedIds));
  return true;
}

export function formatJudgeSyncFailureMessage(source, intro) {
  const payload = source?.payload ?? source;
  const syncResult = payload?.judge_sync ?? payload;
  const failures = Array.isArray(syncResult?.failures) ? syncResult.failures : [];
  if (!failures.length) return '';

  const lines = failures.map((failure, index) => {
    const reason = String(failure?.reason ?? failure?.msg ?? failure?.message ?? '评测机返回未知错误')
      .replace(/\s+/g, ' ')
      .trim() || '评测机返回未知错误';
    return `${index + 1}. ${reason}`;
  });
  return `${String(intro || '').trim()}\n\n${lines.join('\n')}`;
}
