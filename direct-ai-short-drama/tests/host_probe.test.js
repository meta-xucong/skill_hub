// Offline mocks for the Studio host adapter. No SDK, account or network required.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {hostProbe, checkWindows} = require('../scripts/host_probe.js');

function mock() {
  const calls = [];
  const tools = {
    image_gen__imagegen() { throw Error('never generate'); },
    async mcp__openmontage__load({reference}) {
      calls.push(reference);
      return {content:[{text:'rules'}]};
    },
    async mcp__openmontage__setup_guide() {
      calls.push('setup');
      return {structuredContent:{state:{fullAccess:true,productionFolder:'private-path',
        account:{state:'signed-in',connection:{state:'connected'},personal:'do-not-print'},
        connectedProviders:[]}}};
    },
    async mcp__openmontage__production({action,projectId}) {
      calls.push(action);
      return {content:[{text:JSON.stringify({projectId, projects:[{private:'do-not-print'}]})}]};
    },
  };
  return {calls,tools};
}

test('bound projects use read only and return minimal facts', async () => {
  const {calls,tools} = mock();
  const r = await hostProbe(tools,'local','target');
  assert.deepEqual(calls,['studio:bootstrap','studio:orchestration','setup','read']);
  assert.equal(r.studio.read,true);
  assert.equal(r.studio.provider,false);
  assert.doesNotMatch(JSON.stringify(r),/do-not-print|private-path/);
});

test('new projects only list',async () => {
  const {calls,tools} = mock();
  const r = await hostProbe(tools,'local',null);
  assert.equal(r.studio.listed,true);
  assert.equal(calls.at(-1),'list');
});

test('mismatch is rejected', async () => {
  const {tools} = mock();
  tools.mcp__openmontage__production = async () => ({structuredContent:{projectId:'wrong'}});
  assert.equal((await hostProbe(tools,'local','expected')).studio.read,false);
});

test('connection errors are contained', async () => {
  const {tools} = mock();
  tools.mcp__openmontage__setup_guide = async () => {throw Error('private-path');};
  const r = await hostProbe(tools,'local','target');
  assert.equal(r.studio.failed,true);
  assert.doesNotMatch(JSON.stringify(r),/private-path/);
});

test('image-only scope skips Studio',async () => {
  const {calls,tools} = mock();
  const r = await hostProbe(tools,'local',null,'image');
  assert.equal(r.image,true);
  assert.deepEqual(calls,[]);
});

test('PowerShell adapter preserves exit code, escapes quotes and waits for completion', async () => {
  const {tools} = mock();
  const commands=[];
  tools.exec_command = async ({cmd}) => {
    commands.push(cmd);
    if (commands.length===1) return {exit_code:0,output:'{"localId":"a","projectId":null}'};
    return {session_id:9,output:'{"status":'};
  };
  tools.write_stdin = async () => ({exit_code:2,output:'"blocked"}'});
  const r = await checkWindows(tools,{entry:'drama.py',root:"clip's",runtime:'local deps',flags:['--scope','studio','--new-studio']});
  assert.deepEqual(r,{code:2,data:{status:'blocked'}});
  assert.equal(commands.length,2);
  assert.ok(commands.every(c => c.includes("$env:DRAMA_RUNTIME='local deps'")));
  assert.match(commands[0],/'clip''s' host-target/);
  assert.match(commands[1],/preflight --host-stdin/);
});

test('invalid option and multi-line arguments fail before execution', async () => {
  const {tools} = mock();
  let count=0;
  tools.exec_command = async () => {count++;};
  for (const flags of [['--scope=full'],['--scope','submit']]) {
    await assert.rejects(checkWindows(tools,{entry:'drama.py',root:'local',flags}));
  }
  await assert.rejects(checkWindows(tools,{entry:'drama.py',root:'a\nb'}));
  assert.equal(count,0);
});
