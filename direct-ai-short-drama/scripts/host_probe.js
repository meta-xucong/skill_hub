// Run in the agent host with the current project's localId and the exact linked
// production ID (null only for a new production). Never print raw MCP responses.
async function hostProbe(tools, localId, projectId, scope = 'full') {
  const result = {schema: 1, localId, projectId, image: typeof tools.image_gen__imagegen === 'function'};
  const read = async (method, args) => {
    const r = await tools['mcp__openmontage__' + method](args);
    if (!r || r.isError) throw Error('Studio unavailable');
    return r.structuredContent ?? JSON.parse(r.content[0].text);
  };
  if (scope === 'full' || scope === 'studio') {
    const studio = result.studio = {};
    try {
      for (const reference of ['studio:bootstrap', 'studio:orchestration']) {
        const rules = await tools.mcp__openmontage__load({reference});
        if (!rules || rules.isError || !(rules.structuredContent || rules.content?.[0]?.text)) {
          throw Error('Guidance unavailable');
        }
      }
      studio.rules = true;
      const {state} = await read('setup_guide', {});
      studio.signedIn = state.account?.state === 'signed-in';
      studio.connected = state.account?.connection?.state === 'connected';
      studio.fullAccess = state.fullAccess === true;
      studio.folder = !!state.productionFolder;
      studio.provider = Array.isArray(state.connectedProviders) && state.connectedProviders.length > 0;
      if (studio.signedIn && studio.connected) {
        if (projectId === null) {
          studio.listed = Array.isArray((await read('production', {action: 'list'})).projects);
        } else if (typeof projectId === 'string' && projectId.length) {
          const project = await read('production', {action: 'read', projectId});
          studio.read = project.projectId === projectId;
        }
      }
    } catch {
      studio.failed = true;
    }
  }
  result.observed = Date.now() / 1000;
  return result;
}

// First install has no project. Only load guidance and inspect the current connection.
async function installationProbe(tools) {
  const {studio, image} = await hostProbe(tools, 'installation', null);
  const missing = ['rules', 'signedIn', 'connected', 'fullAccess', 'folder', 'listed']
    .filter(key => studio[key] !== true);
  for (const name of ['workspace', 'jobs', 'production_input']) {
    if (typeof tools['mcp__openmontage__' + name] !== 'function') missing.push(name);
  }
  if (studio.rules) {
    for (const reference of ['skill:production.script', 'skill:production.scene-plan']) {
      try {
        const r = await tools.mcp__openmontage__load({reference});
        if (!r || r.isError || !(r.structuredContent || r.content?.[0]?.text)) missing.push(reference);
      } catch {
        missing.push(reference);
      }
    }
  }
  return {openmontage: missing.length ? 'blocked' : 'ready', missing, builtinImageVisible: image};
}

// Agent-side adapter for a PowerShell execution host. Keep tool results private.
// Only the read-only preflight subcommand and its optional local record are allowed.
async function checkWindows(tools, {python = 'python', entry, root, runtime, flags = []}) {
  const quote = (word) => {
    if (typeof word !== 'string' || !word || /[\u0000-\u001f\u2018\u2019\u201a\u201b]/.test(word)) {
      throw Error('Invalid argument');
    }
    return "'" + word.replaceAll("'", "''") + "'";
  };
  const scopeAt = flags.indexOf('--scope');
  const scope = scopeAt < 0 ? 'full' : flags[scopeAt + 1];
  if (!['studio', 'image', 'full'].includes(scope) || flags.some(x => x.includes('='))) {
    throw Error('Use separate option values and select a host scope');
  }
  const cli = '& ' + quote(python) + ' -B ' + quote(entry) + ' ' + quote(root);
  const run = async (cmd) => {
    const setup = "[Console]::OutputEncoding=[Text.Encoding]::UTF8\n$env:PYTHONUTF8='1'\n"
      + (runtime ? "$env:DRAMA_RUNTIME=" + quote(runtime) + "\n" : "");
    let part = await tools.exec_command({cmd: setup + cmd + '\nexit $LASTEXITCODE', yield_time_ms: 30000});
    let output = part.output;
    while (part.session_id) {
      part = await tools.write_stdin({session_id: part.session_id, chars: '', yield_time_ms: 15000});
      output += part.output;
    }
    if (![0, 2].includes(part.exit_code)) throw Error('Preflight execution failed');
    try {
      return {code: part.exit_code, data: JSON.parse(output)};
    } catch {
      throw Error('Check the trusted CLI, flags and project binding');
    }
  };
  const {data: target} = await run(cli + ' host-target');
  const facts = await hostProbe(tools, target.localId, target.projectId, scope);
  const data = quote(JSON.stringify(facts));
  return run(data + ' | ' + cli + ' preflight --host-stdin ' + flags.map(quote).join(' '));
}
if (typeof module !== 'undefined') module.exports = {hostProbe, installationProbe, checkWindows};
