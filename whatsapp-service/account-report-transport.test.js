const test = require('node:test');
const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');
const { AccountRegistry } = require('./account-registry');
const { WhatsAppClientManager } = require('./whatsapp-client-manager');
const groupId = '123@g.us';
const input = { groupId, png: Buffer.from([137,80,78,71,13,10,26,10,1]), caption:'Fictional', reservationKey:'fictional:123@g.us', approved:true, sourceConfirmed:true };
async function fixture(enabled = true) {
    const registry = new AccountRegistry();
    const a = registry.create('A'), b = registry.create('B');
    const clients = new Map();
    const state = { authorized: true, calls: [] };
    const manager = new WhatsAppClientManager(registry, account => {
        const c = new EventEmitter();
        c.initialize = async () => {};
        c.destroy = async () => {};
        c.getChats = async () => [{isGroup:true,id:{_serialized:groupId},name:'Reports'}];
        c.sendMessage = async (...args) => {state.calls.push([account.id,...args]);return {id:{_serialized:'fictional-id'},fromMe:true,to:groupId};};
        clients.set(account.id,c);return c;
    }, enabled ? {reportAuthorization: () => state.authorized, reportMediaFactory: (...args) => ({args})} : {});
    for (const account of [a,b]) {await manager.connect(account.id);clients.get(account.id).emit('authenticated');clients.get(account.id).emit('ready');registry.setGroupApproval(account.id,groupId,true);}
    registry.select(a.id);
    return {registry,a,b,clients,state,manager,run: (changes={}) => manager.sendReportImage(a.id,{...input,...changes})};
}
test('transport disabled by default', async () => {const f=await fixture(false);assert.equal((await f.run()).status,'REJECTED');assert.equal(f.state.calls.length,0);});
test('only selected client receives verified fictional PNG', async () => {const f=await fixture();assert.deepEqual(await f.run(),{status:'SENT',actualSent:true,messageId:'fictional-id'});assert.equal(f.state.calls.length,1);assert.equal(f.state.calls[0][0],f.a.id);assert.equal(f.state.calls[0][1],groupId);assert.equal(f.state.calls[0][2].args[1],input.png.toString('base64'));});
for(const changes of [{approved:false},{sourceConfirmed:false},{groupId:'123@c.us'},{png:Buffer.from('bad')},{caption:''},{reservationKey:''}]) test('reject invalid input '+Object.keys(changes)[0],async()=>{const f=await fixture();assert.equal((await f.run(changes)).status,'REJECTED');assert.equal(f.state.calls.length,0);});
for(const change of ['account','permission','authorization','membership','test-name','disconnect']) test('reject changed '+change,async()=>{const f=await fixture();f.clients.get(f.a.id).getChats=async()=>{if(change==='account')f.registry.select(f.b.id);if(change==='permission')f.registry.setGroupApproval(f.a.id,groupId,false);if(change==='authorization')f.state.authorized=false;if(change==='disconnect')f.clients.get(f.a.id).emit('disconnected');return change==='membership'?[]:[{isGroup:true,id:{_serialized:groupId},name:change==='test-name'?'TEST':'Reports'}];};assert.equal((await f.run()).status,'REJECTED');assert.equal(f.state.calls.length,0);});
test('send failure is uncertain and not retried',async()=>{const f=await fixture();let calls=0;f.clients.get(f.a.id).sendMessage=async()=>{calls++;throw Error('private');};assert.deepEqual(await f.run(),{status:'REVIEW_REQUIRED',actualSent:false});assert.equal(calls,1);});
test('unverified receipt is uncertain',async()=>{const f=await fixture();f.clients.get(f.a.id).sendMessage=async()=>({id:{_serialized:'fake'},fromMe:true,to:'456@g.us'});assert.equal((await f.run()).status,'REVIEW_REQUIRED');});
test('concurrent dispatch and disconnect are blocked while send pending',async()=>{const f=await fixture();let release,entered;const started=new Promise(r=>entered=r);f.clients.get(f.a.id).sendMessage=()=>{entered();return new Promise(r=>release=r);};const pending=f.run();await started;assert.equal((await f.run()).status,'REJECTED');await assert.rejects(f.manager.disconnect(f.a.id),/progress/);release({id:{_serialized:'fake'},fromMe:true,to:groupId});assert.equal((await pending).status,'SENT');});
