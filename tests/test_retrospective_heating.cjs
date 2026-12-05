const assert=require("node:assert/strict");
const fs=require("node:fs"),vm=require("node:vm");
const source=fs.readFileSync("custom_components/tado/www/tado-x-room-diagnostics-card.js","utf8");
const ctx=vm.createContext({Date,Math,Number,Map,Set,Intl});
vm.runInContext(source.slice(source.indexOf("const num="),source.indexOf("function element"))+
 source.slice(source.indexOf("function periodMean("),source.indexOf("class Optimisation extends Base"))+
 "\nthis.compare=historicalComparison;this.targets=historicalTargets;this.build=buildHeatingAnalysis;this.events=analysisEvents;this.eventCoverage=analysisEventCoverage;this.diagnostics=analysisDiagnostics;this.sources=analysisDiagnosticSources;this.quality=analysisQualitySnapshot;this.clock=analysisClock;this.homeSources=analysisHomeSources;",ctx);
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

const hour=3600000, fullStart=Date.parse("2026-12-01T05:00:00Z"),fullEnd=fullStart+5*hour;
const rows5=[0,1,2,3,4].map(i=>({start:fullStart+i*hour,end:fullStart+(i+1)*hour,mean:6}));
const warm=[0,1,2,3,4].map(i=>({start:fullStart+i*hour,end:fullStart+(i+1)*hour,mean:19+i/2}));
const demandRows=rows5.map(r=>({...r,mean:40}));
const r1={id:"1",name:"Living",mapping:{mode:"automatic",sources:["sensor.ref"]},metrics:{temperature:{entity_id:"sensor.t",attributes:{unit_of_measurement:"°C"}},heating:{entity_id:"sensor.d"}}};
const input={start:fullStart,end:fullEnd,zone:"Europe/Brussels",period:"hour",rooms:[r1],stats:{"sensor.out":rows5,"sensor.t":warm,"sensor.d":demandRows},paired:{"1":{reference_temperature:warm}},gas:{data_mode:"live_reconciled",source_hours:5,complete:true,start_time:new Date(fullStart).toISOString(),end_time:new Date(fullEnd).toISOString(),vaillant_heating_kwh:10},capacity:{"1":2},homeSources:{outdoor:"sensor.out"},states:{"sensor.out":{attributes:{unit_of_measurement:"°C"}}},errors:[]};
let a=ctx.build(input);
assert.equal(a.energy.heating_degree_days,2.5);
assert.equal(a.energy.gas_kwh_per_hdd,4);
assert.equal(a.weighted_demand.mean,40);
assert.equal(a.rooms[0].morning_recovery.mean_c,2);
assert.equal(a.rooms[0].morning_recovery.paired_days,1);
assert.equal(a.rooms[0].metrics.reference_temperature.coverage.percent,100);
input.stats["sensor.out"]=rows5.slice(1);
a=ctx.build(input);assert.equal(a.energy.gas_kwh_per_hdd,null);
assert.equal(a.household.outdoor.coverage.hours,4);
input.stats["sensor.out"]=rows5;input.gas.source_hours=4;
assert.equal(ctx.build(input).energy.gas_kwh_per_hdd,null);
assert.equal(ctx.clock(fullStart,"Europe/Brussels").hour,6);
console.log("Heating analysis coverage, HDD, local profile tests passed");

const srcStates={
 "sensor.offset":{entity_id:"sensor.offset",state:"0",attributes:{feature:"tado_x_device_offset_history",tado_home_id:"1",tado_room_id:"2",tado_device_serial:"a",unit_of_measurement:"°C"}},
 "number.offset":{entity_id:"number.offset",state:"0",attributes:{feature:"tado_x_device_temperature_offset",tado_home_id:"1",tado_device_serial:"a"}},
 "sensor.other":{entity_id:"sensor.other",state:"9",attributes:{feature:"tado_x_device_offset_history",tado_home_id:"2",tado_device_serial:"b"}},
 "sensor.effective":{entity_id:"sensor.effective",state:"Home",attributes:{presence_scope:"effective",tado_home_id:"1"}},
 "sensor.home_presence":{entity_id:"sensor.home_presence",state:"home"},
 "sensor.vaillant_historical_energy_quality":{entity_id:"sensor.vaillant_historical_energy_quality",state:"mismatch",attributes:{daily_statuses:{"2026-11-30":{Gas:"verified"},"2026-12-01":{Gas:"mismatch"},"2026-12-02":{Gas:"verified"}}}}
};
const discovered=ctx.sources({states:srcStates},{home_id:"1"});
assert.equal(discovered.offsets.length,1);
assert.equal(discovered.presence.effective,"sensor.effective");
assert.equal(discovered.quality,"sensor.vaillant_historical_energy_quality");
const events=ctx.events([{lu:(fullStart+hour)/1000,s:"Home"},{lu:(fullStart+2*hour)/1000,s:"Away"},{lu:(fullStart+3*hour)/1000,s:"unavailable"}],fullStart,fullEnd);
assert.equal(events.length,3);
const cov=ctx.eventCoverage(events,fullStart,fullEnd);
assert.equal(cov.known_hours,2);assert.equal(cov.expected_hours,5);assert.equal(cov.hours_by_state.unavailable,2);
assert.equal(ctx.events([],fullStart,fullEnd).length,0);
const previous=ctx.events([{lu:(fullStart-hour)/1000,s:"Home"}],fullStart,fullEnd);
assert.equal(previous[0].at,new Date(fullStart).toISOString());
assert.equal(ctx.eventCoverage(previous,fullStart,fullEnd).known_hours,5);
const diag=ctx.diagnostics(discovered,srcStates,{"sensor.offset":rows5.map(r=>({...r,mean:-1}))},{"sensor.offset":[{lu:fullStart/1000,s:"-1"}]},fullStart,fullEnd,"Europe/Brussels","hour",true);
assert.equal(diag.device_offsets[0].current_offset,0);
assert.equal(diag.device_offsets[0].historical_mean.mean,-1);
assert.equal(diag.device_offsets[0].events[0].state,"-1");
assert.equal(diag.vaillant_quality.latest_snapshot.days_with_reported_quality,1);
assert.equal(diag.vaillant_quality.latest_snapshot.daily_statuses_in_selection["2026-12-01"].Gas,"mismatch");
assert.equal(diag.presence.effective.coverage.known_hours,0);
assert.ok(!source.includes("Download analysis CSV"));
assert.ok(!source.includes("function analysisCsv("));
console.log("Heating diagnostics export tests passed");
