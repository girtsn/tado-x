const assert=require("node:assert/strict");
const fs=require("node:fs"),vm=require("node:vm");
const source=fs.readFileSync("custom_components/tado/www/tado-x-room-diagnostics-card.js","utf8");
const ctx=vm.createContext({Date,Math,Number,Map,Set});
vm.runInContext(source.slice(source.indexOf("const num="),source.indexOf("function element"))+
 source.slice(source.indexOf("function celsius("),source.indexOf("class Optimisation extends Base"))+
 "\nthis.compare=historicalComparison;this.targets=historicalTargets;",ctx);
const start=Date.parse("2026-11-20T00:00:00Z"),end=start+3600000;
const row=v=>[{start,end,mean:v}];
const room={id:"1",mapping:{mode:"automatic",sources:["sensor.a","sensor.b"]},metrics:{temperature:{entity_id:"sensor.t",attributes:{unit_of_measurement:"°C"}},heating:{entity_id:"sensor.d"},target_temperature:{entity_id:"sensor.target",attributes:{unit_of_measurement:"°C"}}}};
const states={"sensor.a":{attributes:{unit_of_measurement:"°C"}},"sensor.b":{attributes:{unit_of_measurement:"°F"}}};
const stats={"sensor.a":row(21),"sensor.b":row(71.6),"sensor.t":row(20),"sensor.d":row(80),"target:1":row(20)};
let result=ctx.compare(stats,room,states,"hour");
assert.ok(Math.abs(result.reference_temperature[0].mean-21.5)<1e-6);
assert.ok(Math.abs(result.temperature_discrepancy[0].mean+1.5)<1e-6);
assert.equal(result.heating_above_target[0].mean,100);
assert.equal(result.target_temperature[0].mean,20);
room.mapping={mode:"manual",primary:"sensor.a",sources:["sensor.a","sensor.b"]};
assert.equal(ctx.compare(stats,room,states,"hour").reference_temperature[0].mean,21);
delete stats["sensor.a"];
assert.equal(ctx.compare(stats,room,states,"hour").reference_temperature,undefined);
room.mapping={mode:"automatic",sources:["sensor.b"]};
assert.equal(ctx.compare(stats,room,states,"day").heating_above_target,undefined);
const rows=[{last_updated:new Date(start).toISOString(),state:"heat",attributes:{temperature:20}},{last_updated:new Date(start+1800000).toISOString(),state:"heat",attributes:{temperature:22}}];
assert.equal(ctx.targets(rows,start,end,"°C")[0].mean,21);
console.log("Retrospective heating comparisons passed");
