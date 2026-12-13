"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { createDeliveryHandler } = require("./account-delivery-endpoint");
const id = "01234567-89ab-4cde-8123-456789abcdef";
const groupId = "123@g.us", ticket = "a".repeat(64);
function fixture() {
    const state = { enabled: true, claims: 0, sends: 0, consumed: false };
    const claim = { id, groupId, ticket, approved: true, sourceConfirmed: true,
        reservationKey: `fictional:${groupId}`, png: Buffer.from("fictional"), caption: "Fictional" };
    const options = { readMode: () => state.enabled, claimDelivery: async input => {
        state.claims++; assert.deepEqual(input, {id, groupId, ticket});
        if (state.consumed) return null; state.consumed = true; return claim;
    }, clientManager: { sendReportImage: async (account, input) => {
        state.sends++; assert.equal(account, id); assert.equal(input.png, claim.png);
        return {status: "SENT", actualSent: true, messageId: "fictional-id"};
    }}};
    async function run(body = {groupId, ticket}, json = true) {
        const response = {status(code) {this.code = code; return this;}, json(data) {this.data = data; return this;}};
        await createDeliveryHandler(options)({params: {id}, body, is: () => json}, response);
        return {code: response.code, data: response.data};
    }
    return {state, claim, options, run};
}
test("disabled mode never claims or sends", async () => {const f=fixture();f.state.enabled=false;assert.equal((await f.run()).code,403);assert.equal(f.state.claims+f.state.sends,0);});
test("missing production provider fails closed", async () => {const f=fixture();delete f.options.claimDelivery;assert.equal((await f.run()).code,403);assert.equal(f.state.sends,0);});
for (const body of [null, [], {groupId}, {groupId,ticket:"bad"}, {groupId:"123@c.us",ticket}, {groupId,ticket,approved:true}]) test(`invalid request ${JSON.stringify(body)}`, async () => {const f=fixture();assert.equal((await f.run(body)).code,400);assert.equal(f.state.claims,0);});
test("requires JSON", async () => {const f=fixture();assert.equal((await f.run(undefined,false)).code,400);assert.equal(f.state.claims,0);});
test("one-time claim permits only one simulated dispatch", async () => {const f=fixture();const results=await Promise.all([f.run(),f.run()]);assert.deepEqual(results.map(x=>x.code).sort(),[200,409]);assert.deepEqual(results.find(x=>x.code===200).data,{id,groupId,status:"SENT",actualSent:true,messageId:"fictional-id"});assert.equal(f.state.sends,1);});
for (const changes of [{id:"wrong"},{groupId:"456@g.us"},{ticket:"b".repeat(64)},{approved:false},{sourceConfirmed:false},{reservationKey:"wrong"}]) test(`reject mismatched claim ${Object.keys(changes)[0]}`, async () => {const f=fixture();Object.assign(f.claim,changes);assert.equal((await f.run()).data.status,"REVIEW_REQUIRED");assert.equal(f.state.sends,0);});
test("mode rechecked after claim", async () => {const f=fixture();const claim=f.options.claimDelivery;f.options.claimDelivery=async x=>{const result=await claim(x);f.state.enabled=false;return result;};assert.equal((await f.run()).data.status,"REVIEW_REQUIRED");assert.equal(f.state.sends,0);});
for (const result of [{status:"REJECTED",actualSent:false},{status:"SENT",actualSent:true},{status:"SENT",actualSent:false,messageId:"x"},null]) test(`unverified receipt ${JSON.stringify(result)}`,async()=>{const f=fixture();f.options.clientManager.sendReportImage=async()=>result;assert.equal((await f.run()).data.status,"REVIEW_REQUIRED");});
test("claim exception sanitized",async()=>{const f=fixture();f.options.claimDelivery=async()=>{throw Error("private secret");};assert.deepEqual((await f.run()).data,{id,groupId,status:"REVIEW_REQUIRED",actualSent:false});assert.equal(f.state.sends,0);});
