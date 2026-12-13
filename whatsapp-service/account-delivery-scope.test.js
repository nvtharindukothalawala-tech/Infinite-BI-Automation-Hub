const test = require('node:test');
const assert = require('node:assert/strict');
const { createClaimScope } = require('./account-delivery-scope');
const input = { groupId:'123@g.us', reservationKey:'report-v1-2026-12-13-run-1:123@g.us' };
const identity = {id:'a', ...input};
test('authorization exists only during matching dispatch', async()=>{
    const scope=createClaimScope({readMode:()=>true});
    assert.equal(scope.authorize(identity),false);
    await scope.dispatch({sendReportImage:async()=>{
        assert.equal(scope.authorize(identity),true);
        assert.equal(scope.authorize({...identity,id:'b'}),false);
        assert.equal(scope.authorize({...identity,groupId:'456@g.us'}),false);
        assert.equal((await scope.dispatch({},'a',input)).status,'REJECTED');
    }},'a',input);
    assert.equal(scope.authorize(identity),false);
});
test('mode changes and deadline invalidate scope', async()=>{
    let enabled=true, now=0;
    const scope=createClaimScope({readMode:()=>enabled,now:()=>now});
    await scope.dispatch({sendReportImage:async()=>{
        enabled=false;assert.equal(scope.authorize(identity),false);
        enabled=true;now=30000;assert.equal(scope.authorize(identity),false);
    }},'a',input);
});
test('scope removed on transport exception',async()=>{
    const scope=createClaimScope({readMode:()=>true});
    await assert.rejects(scope.dispatch({sendReportImage:async()=>{throw Error('mock');}},'a',input));
    assert.equal(scope.authorize(identity),false);
});
