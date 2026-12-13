const test = require('node:test');
const assert = require('node:assert/strict');
const { createClaimProvider } = require('./account-delivery-claim-provider');
const id='01234567-89ab-4cde-8123-456789abcdef', groupId='123@g.us', ticket='a'.repeat(64);
const png=Buffer.from([137,80,78,71,13,10,26,10,1]);
const claim={id,groupId,ticket,reservationKey:`report-v1-2026-12-13-run-1:${groupId}`,caption:'Fictional',png:png.toString('base64'),approved:true,sourceConfirmed:true};
const env={WHATSAPP_V2_REPORT_DELIVERY_ENABLED:'true',WHATSAPP_V2_ACCOUNT_MODE:'true',INFINITE_TRUSTED_WORKSTATION_MODE:'true',INFINITE_LOCAL_REPORTING_ENABLED:'true',INFINITE_RUNTIME_PROFILE:'local',INFINITE_REPORT_API_TOKEN:'a'.repeat(32),WHATSAPP_INTERNAL_API_TOKEN:'b'.repeat(32)};
const input={id,groupId,ticket};
function fixture(changes={},settings={},status=200){
    const calls=[];
    const run=createClaimProvider({env:{...env,...settings},fetchImpl:async(...args)=>{calls.push(args);return new Response(JSON.stringify({...claim,...changes}),{status});}});
    return {calls,run:()=>run(input)};
}
test('claim provider returns bounded PNG and uses both tokens on fixed loopback',async()=>{
    const f=fixture();assert.deepEqual(await f.run(),{...claim,png});assert.equal(f.calls.length,1);
    const [url,options]=f.calls[0];assert.equal(url,`http://127.0.0.1:8000/api/whatsapp/accounts/${id}/delivery-claim`);
    assert.equal(options.redirect,'error');assert.equal(options.headers['X-API-Key'],env.INFINITE_REPORT_API_TOKEN);
    assert.equal(options.headers['X-WhatsApp-Token'],env.WHATSAPP_INTERNAL_API_TOKEN);assert.deepEqual(JSON.parse(options.body),{groupId,ticket});
});
for(const change of [{id:'wrong'},{groupId:'456@g.us'},{ticket:'b'.repeat(64)},{approved:false},{sourceConfirmed:false},{reservationKey:'wrong:123@g.us'},{png:'bad'},{png:claim.png+'\n'},{caption:''},{secret:'hidden'}]) test('reject claim '+Object.keys(change)[0],async()=>{const f=fixture(change);assert.equal(await f.run(),null);assert.equal(f.calls.length,1);});
for(const settings of [{WHATSAPP_V2_REPORT_DELIVERY_ENABLED:'false'},{INFINITE_REPORT_API_TOKEN:''},{WHATSAPP_INTERNAL_API_TOKEN:''},{WHATSAPP_GATEWAY_ENABLED:'true'}]) test('deny unsafe configuration '+Object.keys(settings)[0],async()=>{const f=fixture({},settings);assert.equal(await f.run(),null);assert.equal(f.calls.length,0);});
test('failed claim is not retried',async()=>{const f=fixture({}, {},409);assert.equal(await f.run(),null);assert.equal(f.calls.length,1);});
