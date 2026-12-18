const {test}=require("node:test");
const assert=require("node:assert/strict");
const {duelStats}=require("../lib/duelStats.ts");
test("opener and duel matrix ignore friendly fire and world deaths, even out of order",()=>{
 const k=(attacker,victim,tick,round=1)=>({attacker,victim,tick,round});
 const d=duelStats([k("a","b",9,2),k("a","b",6),k("c","a",1),k("b","c",5),k(null,"a",0),k("b","b",2)],{players:["a","c"]},{players:["b"]});
 assert.deepEqual(d.opening.map(x=>x.tick),[5,9]);
 assert.equal(d.count("a","b"),2);
 assert.equal(d.count("c","a"),0);
});
test("records both 1v2 loss and 1v1 win once, preserving the first eligible tick",()=>{
 const {clutchAttempts}=require("../lib/duelStats.ts");
 const rnd={number:2,t_players:["a","b"],ct_players:["x","y"],winner:"CT"};
 const kills=["a","x","b"].map((victim,i)=>({round:2,tick:i+10,victim}));
 assert.deepEqual(clutchAttempts([rnd],kills.reverse()),[
  {id:"b",round:2,tick:10,enemies:2,won:false},
  {id:"y",round:2,tick:11,enemies:1,won:true}
 ]);
 assert.ok(clutchAttempts([{...rnd,winner:null}],kills).every(item=>item.won===null));
});
