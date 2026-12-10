/* Offline regression: Home Assistant user localization wins over browser locale. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");
const file=path.resolve(__dirname,"../custom_components/tado/www/tado-x-date-range-picker.js");
const mocks={
  HTMLElement:class{
    attachShadow(){return {addEventListener(){},replaceChildren(){}};}
    dispatchEvent(){}
    get isConnected(){return false;}
  },
  CustomEvent:class{constructor(type,options){this.type=type;this.detail=options?.detail;}},
  customElements:{get(){return null;},define(){}},
  navigator:{language:"en-US"},
  window:{customCards:[]},
  Intl,Date,URL,console,
};
const source=fs.readFileSync(file,"utf8")
  .replaceAll("import.meta.url",JSON.stringify("https://example.test/picker.js?v=1"))
  .replace(/^export\s*\{[^}]+\};?\s*$/gm,"");
vm.runInNewContext(source+`\nthis.firstWeekday=xhFirstWeekday;this.presetRange=xhPresetRange;this.Picker=TadoXDateRangePicker;this.api={xhZone,xhFirstWeekday,xhSelection,xhRestoreRange};`,mocks,{filename:file});
const {firstWeekday,presetRange,Picker}=mocks;
const profile=(day,language="en-US")=>({locale:{first_weekday:day,language}});
assert.equal(firstWeekday(profile("monday")),1);
assert.equal(firstWeekday(profile("sunday")),0);
assert.equal(firstWeekday(profile("saturday")),6);
assert.equal(firstWeekday(profile("language","en-GB")),1);
assert.equal(firstWeekday(profile("language","en-US")),0);
const sunday=new Date(2026,10,8,12);
const weekStart=(setting)=>new Date(presetRange("week",sunday,setting).start).toDateString();
assert.equal(weekStart(profile("monday")),new Date(2026,10,2).toDateString());
assert.equal(weekStart(profile("sunday")),new Date(2026,10,8).toDateString());
assert.equal(weekStart(profile("saturday")),new Date(2026,10,7).toDateString());
const picker=new Picker();
picker.range=presetRange("week",new Date(),profile("monday"));
picker.hass=profile("monday");
picker.hass=profile("sunday");
assert.equal(picker.range.start,presetRange("week",new Date(),profile("sunday")).start,
  "Live profile change recalculates this-week range");
const scheduleFile=path.resolve(__dirname,"../custom_components/tado/www/tado-x-schedule-card.js");
const scheduleCode=fs.readFileSync(scheduleFile,"utf8")
  .replaceAll("import.meta.url",JSON.stringify("https://example.test/schedule.js?v=1"));
const scheduleMocks={...mocks};
vm.runInNewContext(scheduleCode+"\nthis.Schedule=TadoXScheduleCard;",scheduleMocks,{filename:scheduleFile});
const card=new scheduleMocks.Schedule();
card._hass=profile("sunday");
assert.equal(Array.from(card._displayDays()).join(","),
  "SUNDAY,MONDAY,TUESDAY,WEDNESDAY,THURSDAY,FRIDAY,SATURDAY");
card._hass=profile("monday");
assert.equal(Array.from(card._displayDays()).join(","),
  "MONDAY,TUESDAY,WEDNESDAY,THURSDAY,FRIDAY,SATURDAY,SUNDAY");

// Date boundaries must follow Home Assistant's configured timezone regardless
// of the viewing phone's timezone, including 23/25-hour DST days.
const brussels={config:{time_zone:"Europe/Brussels"},
  locale:{first_weekday:"monday",language:"en-GB"}};
const nearMidnight=new Date("2026-11-22T23:30:00.000Z"); // Nov 23 in Brussels
const previous= presetRange("yesterday",nearMidnight,brussels);
assert.equal(previous.start,"2026-11-21T23:00:00.000Z");
assert.equal(previous.end,"2026-11-22T23:00:00.000Z");
const spring=presetRange("today",new Date("2026-03-29T12:00:00.000Z"),brussels);
assert.equal(spring.start,"2026-03-28T23:00:00.000Z");
assert.equal(spring.end,"2026-03-29T22:00:00.000Z"); // 23h DST
const autumn=presetRange("today",new Date("2026-10-25T12:00:00.000Z"),brussels);
assert.equal(autumn.start,"2026-10-24T22:00:00.000Z");
assert.equal(autumn.end,"2026-10-25T23:00:00.000Z"); // 25h DST
const specificDay=new Picker();
specificDay.hass=brussels;
specificDay._dayClick(new Date(Date.UTC(2026,10,22)));
assert.equal(specificDay._draftEnd.toISOString(),"2026-11-23T00:00:00.000Z",
  "First click should already select one complete calendar day");
specificDay._apply(specificDay._draftStart,specificDay._draftEnd,"custom");
assert.equal(specificDay.range.start,previous.start);
assert.equal(specificDay.range.end,previous.end);
const york={config:{time_zone:"America/New_York"},locale:{first_weekday:"sunday"}};
const yorkToday=presetRange("today",nearMidnight,york);
assert.equal(yorkToday.start,"2026-11-22T05:00:00.000Z");
assert.equal(yorkToday.end,"2026-11-23T05:00:00.000Z");

// Profile preference must win over the device vs server timezone choice.
const originalDeviceTZ=process.env.TZ;
try{
  process.env.TZ="Europe/Riga"; // travelling: winter UTC+2; HA Brussels UTC+1
  const userServer={config:{time_zone:"Europe/Brussels"},
    locale:{time_zone:"server",first_weekday:"monday",language:"en-GB"}};
  const userLocal={config:{time_zone:"Europe/Brussels"},
    locale:{time_zone:"local",first_weekday:"monday",language:"en-GB"}};
  const serverDay=presetRange("yesterday",nearMidnight,userServer);
  const localDay=presetRange("yesterday",nearMidnight,userLocal);
  assert.equal(serverDay.start,"2026-11-21T23:00:00.000Z");
  assert.equal(serverDay.end,"2026-11-22T23:00:00.000Z");
  assert.equal(localDay.start,"2026-11-21T22:00:00.000Z");
  assert.equal(localDay.end,"2026-11-22T22:00:00.000Z");
  const travelling=new Picker();
  travelling.hass=userServer;
  travelling._dayClick(new Date(Date.UTC(2026,10,22)));
  travelling._apply(travelling._draftStart,travelling._draftEnd,"custom");
  assert.equal(travelling.range.start,serverDay.start);
  travelling.hass=userLocal;
  assert.equal(travelling.range.start,localDay.start);
  assert.equal(travelling.range.end,localDay.end);
  travelling.hass=userServer;
  assert.equal(travelling.range.start,serverDay.start);
  assert.equal(travelling.range.end,serverDay.end);
  const localSpring=presetRange("today",new Date("2026-03-29T12:00:00.000Z"),userLocal);
  assert.equal(localSpring.start,"2026-03-28T22:00:00.000Z");
  assert.equal(localSpring.end,"2026-03-29T21:00:00.000Z");
  const localAutumn=presetRange("today",new Date("2026-10-25T12:00:00.000Z"),userLocal);
  assert.equal(localAutumn.start,"2026-10-24T21:00:00.000Z");
  assert.equal(localAutumn.end,"2026-10-25T22:00:00.000Z");
  assert.equal(new Date(localAutumn.end)-new Date(localAutumn.start),25*3600000);
  assert.equal(new Date(localSpring.end)-new Date(localSpring.start),23*3600000);
}finally{
  if(originalDeviceTZ===undefined)delete process.env.TZ;
  else process.env.TZ=originalDeviceTZ;
}

console.log("Home Assistant first-weekday regression tests passed");

const {xhSelection,xhRestoreRange}=mocks.api;
const january=new Date("2026-01-15T12:00:00Z");
const rolling=xhSelection(presetRange("month",january,brussels),brussels);
assert.equal(xhRestoreRange(rolling,brussels,nearMidnight).start,
  presetRange("month",nearMidnight,brussels).start);
const fixed=xhSelection({...spring,fixed:true},brussels);
assert.equal(xhRestoreRange(fixed,york,nearMidnight).start,"2026-03-29T04:00:00.000Z");
for(const invalid of [null,{preset:"obsolete"},{preset:"custom",start:"bad",end:"2026-03-30"},
  {preset:"custom",start:"2026-02-30",end:"2026-03-03"},
  {preset:"custom",start:"2020-01-01",end:"2026-03-03"}]){
  assert.equal(xhRestoreRange(invalid,brussels,nearMidnight).preset,"week");
}
const shifted=new Picker();
shifted.hass=brussels;
shifted._usePreset("week");
shifted._shift(-1);
assert.equal(shifted.range.fixed,true);
assert.equal(xhRestoreRange(xhSelection(shifted.range,brussels),brussels).start,shifted.range.start);
const shiftedHours=new Picker();
shiftedHours.hass=brussels;
shiftedHours._usePreset("last24");
shiftedHours._shift(-1);
assert.equal(xhRestoreRange(xhSelection(shiftedHours.range,brussels),york).end,shiftedHours.range.end);

const panelFile=path.resolve(__dirname,"../custom_components/tado/www/tado-x-managed-panel.js");
const panelCode=fs.readFileSync(panelFile,"utf8")
  .replaceAll("import.meta.url",JSON.stringify("https://example.test/panel.js?v=1"));
const storage=new Map();
const panelMocks={...mocks,api:mocks.api,
  localStorage:{getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value)}};
vm.runInNewContext(panelCode+"\nxhDatePicker=api;this.Panel=TadoXManagedHeatingPanel;",
  panelMocks,{filename:panelFile});
const makePanel=(user="first",entry="home",profile=brussels)=>{
  const panel=new panelMocks.Panel();
  panel._hass={...profile,user:{id:user}};
  panel._panel={config:{config_entry:entry}};
  panel._syncDateRange();
  return panel;
};
const first=makePanel();
const history={dateRange:null},consumption={dateRange:null};
first._cards=[history,consumption,{}];
first._setDateRange({...spring,fixed:true});
assert.equal(history.dateRange,consumption.dateRange);
assert.equal(makePanel()._dateRange.start,spring.start);
assert.equal(makePanel("second")._dateRange.preset,"week");
assert.equal(makePanel("first","other-home")._dateRange.preset,"week");
first._tab="schedules";
first._syncDateRange();
assert.equal(first._dateRange.start,spring.start);
first._hass={...york,user:{id:"first"}};
first._syncDateRange();
assert.equal(first._dateRange.start,makePanel("first","home",york)._dateRange.start);
assert.equal(first._dateRange.start,"2026-03-29T04:00:00.000Z");
storage.set(first._dateScope,"{invalid");
assert.equal(makePanel()._dateRange.preset,"week");
Object.defineProperty(panelMocks,"localStorage",{get(){throw new Error("Storage disabled");}});
const disabledStorage=makePanel();
disabledStorage._setDateRange({...spring,fixed:true});
assert.equal(disabledStorage._dateRange.start,spring.start);
console.log("Heating date selection persistence tests passed");
