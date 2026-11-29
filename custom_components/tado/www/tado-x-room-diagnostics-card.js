/* Device offsets for all X homes; local room analysis only when opted in. */
const version=(new URL(import.meta.url).searchParams.get("v")||"dev").replace(/\./g,"-");
const scoped=name=>name+"-v"+version;
const {xhZone}=await import("./x-date-range-picker.js?v="+encodeURIComponent(new URL(import.meta.url).searchParams.get("v")||"dev"));
const num=v=>v!==null&&v!==undefined&&v!==""&&Number.isFinite(Number(v))?Number(v):null;
const fmt=(v,unit="")=>v==null?"—":Number(v).toLocaleString(undefined,{maximumFractionDigits:1})+unit;
const nameOf=s=>s?.attributes?.friendly_name||s?.entity_id||"";
const time=v=>{const n=typeof v==="number"?v:Date.parse(v);return Number.isFinite(n)?(n<1e11?n*1000:n):null;};
function element(tag,label,cls){
  const node=document.createElement(tag);
  if(label!=null)node.textContent=label;
  if(cls)node.className=cls;
  return node;
}
function button(label,fn){
  const b=element("button",label);b.type="button";b.addEventListener("click",fn);return b;
}
function moreInfo(host,id){
  host.dispatchEvent(new CustomEvent("hass-more-info",{bubbles:true,composed:true,detail:{entityId:id}}));
}
const CSS=`
:host{display:block;color:var(--primary-text-color);font:inherit}
ha-card{display:block;padding:16px;border-radius:12px;border:1px solid var(--divider-color,#ddd)}
h2{font-size:19px;margin:0 0 10px;font-weight:600}
h3{font-size:15px;margin:12px 0 6px}
p{line-height:1.5;margin:7px 0}
.note{font-size:12px;color:var(--secondary-text-color,#777)}
details{border-top:1px solid var(--divider-color,#ddd);padding:10px 0}
summary{cursor:pointer;font-weight:500;line-height:1.45}
.row{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:6px 0}
.actions{display:flex;gap:6px;flex-wrap:wrap}
button,select{font:inherit;color:inherit;background:var(--card-background-color,#fff);border:1px solid var(--divider-color,#aaa);border-radius:6px;padding:7px;max-width:100%}
button{cursor:pointer}button:disabled{opacity:.5;cursor:not-allowed}
select{min-width:0;width:100%;margin:4px 0 8px}
.table-wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px;white-space:nowrap;font-variant-numeric:tabular-nums}
th,td{padding:8px 6px;border-bottom:1px solid var(--divider-color,#ddd);text-align:right}
th:first-child,td:first-child{text-align:left}
svg{display:block;width:100%;max-height:290px}
.legend{display:flex;gap:12px;flex-wrap:wrap;font-size:12px}
.legend span:before{content:"";display:inline-block;width:10px;height:10px;margin-right:4px;background:var(--series)}
.error{color:var(--error-color,#c33)}
@media(max-width:600px){ha-card{padding:10px}table{white-space:normal}thead,tr:first-child{display:none}tr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));padding:6px 0;border-bottom:1px solid var(--divider-color,#ddd)}td{border:0;text-align:left;padding:4px 2px;font-size:12px}td:first-child{grid-column:1/-1;font-weight:600;font-size:14px}td:not(:first-child):before{content:attr(data-label);display:block;font-size:10px;color:var(--secondary-text-color,#888)}svg{min-height:170px}}
`;
const roleLabel={radiator:"Radiator thermostat",wireless_temperature_sensor:"Wireless temperature sensor",wired_thermostat:"Wired thermostat",unknown:"Unidentified device"};
const methodLabel={inferred_wall_sensor:"Wall sensor (inferred)",inferred_single_radiator:"Single radiator (inferred)",inferred_radiator_average:"Radiator average (inferred)",unknown:"Unknown / ambiguous"};
class Base extends HTMLElement{
  constructor(){super();this.attachShadow({mode:"open"});this._cfg={};this._hass=null;this._open=new Set();}
  setConfig(cfg){this._cfg=cfg||{};}
  _inHome(s){return String(s.attributes?.tado_home_id)===String(this._cfg.home_id);}
  _card(){const root=this.shadowRoot;root.replaceChildren();const style=element("style",CSS);root.append(style);
    const card=element("ha-card");card.append(element("h2",this._cfg.title||"Room diagnostics"));root.append(card);return card;}
  _details(key,title){const d=element("details");d.open=this._open.has(key);
    d.addEventListener("toggle",()=>{if(d.open)this._open.add(key);else this._open.delete(key);});
    d.append(element("summary",title));return d;}
  _states(){return Object.values(this._hass?.states||{}).filter(s=>this._inHome(s));}
  _rooms(){const rooms=new Map();
    for(const s of this._states()){
      const a=s.attributes||{};if(a.feature!=="tado_x_room_temperature_method")continue;
      rooms.set(String(a.tado_room_id),{id:String(a.tado_room_id),name:a.room_name||nameOf(s),method:s.state,inventory:a,metrics:{}});
    }
    for(const s of this._states()){
      const a=s.attributes||{},room=rooms.get(String(a.tado_room_id));if(!room)continue;
      if(a.feature==="tado_x_household_optimisation"){
        room.metrics[a.metric]=s;
        room.mapping={primary:a.primary_reference||"",additional:a.additional_references||[],changed:a.mapping_changed_at,
          mode:a.reference_mode||"automatic",sources:a.reference_sources||[],candidates:a.automatic_candidates||[],
          readings:a.reference_readings_celsius||{},valid:a.reference_valid_count||0,spread:a.reference_spread_celsius,
          area:a.reference_area_name,areaReason:a.reference_area_resolution,excluded:a.excluded_references||[],filtered:a.filtered_appliance_sources||[],climateId:a.climate_entity_id};
      }else if(a.tado_room_metric==="temperature"||a.tado_room_metric==="heating")room.metrics[a.tado_room_metric]=s;
    }
    return [...rooms.values()].sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true}));
  }
}
class DeviceOffsets extends Base{
  set hass(value){this._hass=value;const key=JSON.stringify(this._states().filter(s=>["tado_x_room_temperature_method","tado_x_device_temperature_offset","tado_x_device_offset_history"].includes(s.attributes?.feature)).map(s=>[s.entity_id,s.state,s.attributes]));
    if(key!==this._key){this._key=key;this._render();}}
  connectedCallback(){this._render();}
  _render(){if(!this._hass)return;const card=this._card();
    card.append(element("p","Device-specific calibration. Open the native HA number control to edit an individual device; the integration checks for confirmation; if delayed, the next regular poll reconciles it. The reported room temperature refreshes on the next normal poll.","note"));
    const states=this._states(),rooms=this._rooms();
    if(!rooms.length){card.append(element("p","No room measurement inventory is available yet.","note"));return;}
    for(const room of rooms){
      const d=this._details(room.id,room.name+" · "+(methodLabel[room.method]||"Unknown"));
      const a=room.inventory;
      d.append(element("p","Reported room temperature: "+fmt(num(a.reported_room_temperature_celsius)," °C"),"note"));
      const status={matches_offset_adjusted:"Matches calculated corrected temperature",matches_unadjusted:"Matches unadjusted API temperature",consistent_but_indistinguishable:"Both calculations match (offset effect cannot be distinguished)",different_snapshot_or_method:"Does not match; readings may be from different times",unavailable:"Insufficient measurements"};
      d.append(element("p","Expected corrected: "+fmt(a.expected_corrected_celsius," °C")+" · "+(status[a.offset_consistency]||"Comparison unavailable"),"note"));
      for(const dev of a.devices||[]){
        const row=element("div",null,"row"),label=element("div");
        label.append(element("strong",roleLabel[dev.role]||"Device"));
        label.append(element("div",[dev.model,dev.serial,(a.reference_serials||[]).includes(dev.serial)?"inferred reference":""].filter(Boolean).join(" · "),"note"));
        if(dev.api_temperature_as_measured!=null)label.append(element("div","API measured "+fmt(dev.api_temperature_as_measured," °C")+" · offset "+fmt(dev.offset_celsius," °C")+" · calculated "+fmt(dev.offset_celsius==null?null:dev.api_temperature_as_measured+dev.offset_celsius," °C"),"note"));
        row.append(label);
        const actions=element("div",null,"actions");
        const offset=states.find(s=>s.attributes?.feature==="tado_x_device_temperature_offset"&&s.attributes.tado_device_serial===dev.serial);
        const history=states.find(s=>s.attributes?.feature==="tado_x_device_offset_history"&&s.attributes.tado_device_serial===dev.serial);
        if(offset&&num(offset.state)!=null)actions.append(button("Offset "+fmt(num(offset.state)," °C"),()=>moreInfo(this,offset.entity_id)));
        else actions.append(element("span","Offset unavailable","note"));
        if(history)actions.append(button("History",()=>moreInfo(this,history.entity_id)));
        row.append(actions);d.append(row);
      }
      card.append(d);
    }
    card.append(element("p","Reference selection is inferred from known device types; no offset is applied again in HA. Legacy climate offset service remains unchanged.","note"));
  }
}
function periodMean(rows,start,end,period){
  let weight=0,sum=0,count=0;
  for(const row of Array.isArray(rows)?rows:[]){
    const v=num(row.mean),a=time(row.start);
    let b=time(row.end);
    if(a==null||v==null)continue;
    if(b==null){const next=new Date(a);
      if(period==="month")next.setUTCMonth(next.getUTCMonth()+1);
      else next.setTime(a+(period==="day"?86400000:3600000));
      b=next.getTime();}
    const duration=Math.max(0,Math.min(b,end)-Math.max(a,start));
    if(!duration)continue;
    weight+=duration;sum+=v*duration;count++;
  }
  return {mean:weight?sum/weight:null,coveredHours:weight/3600000,count};
}
function totalGas(data,name){
  const values=(data?.series||[]).map(row=>num(row[name])).filter(v=>v!=null);
  return values.length?values.reduce((a,b)=>a+b,0):null;
}
function celsius(v,unit){
  if(v==null)return null;
  return unit==="°F"?(v-32)*5/9:unit==="K"?v-273.15:unit==="°C"?v:null;
}
// Historical comparisons are recomputed from aligned source statistics using
// today's reference selection; never write or backfill Recorder records.
function median(values){
  const a=values.filter(v=>v!=null).sort((x,y)=>x-y);
  return a.length?(a[(a.length-1)>>1]+a[a.length>>1])/2:null;
}
function statsMap(rows,unit,convert=true){
  return new Map((rows||[]).filter(r=>time(r.start)!=null&&num(r.mean)!=null).map(r=>[time(r.start),{...r,mean:convert?celsius(num(r.mean),unit):num(r.mean)}]).filter(([,r])=>r.mean!=null));
}
function historicalComparison(stats,room,states,period){
  const result={},mapping=room.mapping||{},sources=mapping.mode==="manual"?(mapping.primary?[mapping.primary]:[]):mapping.sources||[];
  const sourceMaps=sources.map(id=>statsMap(stats[id],states[id]?.attributes?.unit_of_measurement));
  const tado=statsMap(stats[room.metrics.temperature?.entity_id],room.metrics.temperature?.attributes?.unit_of_measurement);
  const demand=statsMap(stats[room.metrics.heating?.entity_id],null,false);
  const target=statsMap(stats[room.metrics.target_temperature?.entity_id],room.metrics.target_temperature?.attributes?.unit_of_measurement);
  const fallback=statsMap(stats["target:"+room.id],"°C");
  const keys=new Set([...sourceMaps.flatMap(m=>[...m.keys()]),...tado.keys(),...demand.keys(),...target.keys(),...fallback.keys()]);
  const add=(key,base,value)=>{if(value==null||!base)return;(result[key]??=[]).push({start:base.start,end:base.end,mean:value});};
  for(const t of [...keys].sort((a,b)=>a-b)){
    const refs=sourceMaps.map(m=>m.get(t)).filter(Boolean),ref=median(refs.map(r=>r.mean));
    const tr=tado.get(t),dr=demand.get(t),tar=target.get(t)||fallback.get(t);
    const base=tr||dr||refs[0]||tar,delta=ref!=null&&tr?tr.mean-ref:null;
    add("reference_temperature",refs[0],ref);
    add("temperature_discrepancy",tr,delta);
    add("target_temperature",tar,tar?.mean);
    add("temperature_spread",refs[0],refs.length>=2?Math.max(...refs.map(r=>r.mean))-Math.min(...refs.map(r=>r.mean)):null);
    if(period==="hour"){
      add("temperature_deficit",base,ref!=null&&tar?Math.max(0,tar.mean-ref):null);
      add("discrepancy_idle",tr,dr?.mean===0?delta:null);
      add("discrepancy_active",tr,dr?.mean>=50?delta:null);
      add("heating_above_target",base,dr&&ref!=null&&tar?(dr.mean>=10&&ref>tar.mean+0.3?100:0):null);
    }
  }
  return result;
}
function historicalTargets(rows,start,end,unit){
  // Full climate history is used only for a bounded recent date selection.
  // Attribute-only setpoint changes are retained; unknown/off clears a value.
  const events=(rows||[]).map(r=>({t:time(r.last_updated??r.lu??r.last_changed??r.lc),
    v:["off","unknown","unavailable"].includes(r.state)?null:celsius(num(r.attributes?.temperature),unit)})).filter(r=>r.t!=null).sort((a,b)=>a.t-b.t);
  const buckets=new Map();
  for(let i=0;i<events.length;i++){
    const a=events[i],stop=Math.min(end,events[i+1]?.t??end);
    if(a.v==null)continue;
    for(let t=Math.max(start,a.t);t<stop;){
      const hour=Math.floor(t/3600000)*3600000,next=Math.min(stop,hour+3600000),duration=next-t;
      const b=buckets.get(hour)||{sum:0,weight:0};b.sum+=a.v*duration;b.weight+=duration;buckets.set(hour,b);t=next;
    }
  }
  return [...buckets].map(([t,b])=>({start:t,end:t+3600000,mean:b.sum/b.weight}));
}
class Optimisation extends Base{
  constructor(){super();this._stats={};this._paired={};this._gas=null;this._capacity={};this._request=0;this._period="hour";this._busy=false;this._error="";this._mappingMessage="";this._range=null;this._key="";}
  _enabled(){return this._states().some(s=>s.attributes?.feature==="household_vaillant_mypyllant_gas_allocation"&&s.state==="on");}
  set dateRange(value){if(!value||(this._range?.start===value.start&&this._range?.end===value.end))return;this._range=value;if(this.isConnected)this._load();}
  get dateRange(){return this._range;}
  set hass(value){this._hass=value;if(!this.isConnected)return;
    const rooms=this._rooms(),ids=this._sourceKey(rooms);
    if(ids!==this._ids){this._ids=ids;this._load();return;}
    // Avoid replacing a selector while a user is configuring a room.
    if(this.shadowRoot.activeElement)return;
    const key=JSON.stringify(rooms.map(r=>[r.id,r.mapping,Object.values(r.metrics).map(s=>s.state)]));
    if(key!==this._key){this._key=key;this._render();}
  }
  connectedCallback(){this._load();}
  disconnectedCallback(){this._request++;}
  async _call(service,data){
    const response=await this._hass.callWS({type:"call_service",domain:"tado",service,
      service_data:{...data,config_entry:this._cfg.config_entry},return_response:true});
    return response?.response??response;
  }
  _sourceKey(rooms){return JSON.stringify(rooms.map(r=>[r.id,Object.values(r.metrics).map(s=>s.entity_id).sort(),r.mapping?.mode,r.mapping?.primary,r.mapping?.sources,r.mapping?.climateId]));}
  async _load(){
    if(!this._hass||!this.isConnected||!this._range||!this._enabled()){this._render();return;}
    const start=new Date(this._range.start),end=new Date(Math.min(Date.parse(this._range.end),Date.now()));
    if(!Number.isFinite(+start)||!Number.isFinite(+end)||end<=start){this._stats={};this._gas=null;this._render();return;}
    const rooms=this._rooms();
    const ids=[...new Set(rooms.flatMap(r=>[...Object.values(r.metrics).map(s=>s.entity_id),...(r.mapping?.sources||[])]))];
    this._ids=this._sourceKey(rooms);
    const request=++this._request;this._busy=true;this._error="";this._render();
    const days=(end-start)/86400000;
    const period=days<=31?"hour":days<=92?"day":"month";
    try{
      const result=await Promise.allSettled([
        ids.length?this._hass.callWS({type:"recorder/statistics_during_period",start_time:start.toISOString(),end_time:end.toISOString(),statistic_ids:ids,period,types:["mean"]}):Promise.resolve({}),
        this._call("x_heating_allocation_history",{start_time:start.toISOString(),end_time:end.toISOString(),time_zone:xhZone(this._hass)}),
        this._call("x_radiator_capacity_report",{}),
        period==="hour"&&rooms.some(r=>r.mapping?.climateId)?this._hass.callWS({type:"history/history_during_period",start_time:start.toISOString(),end_time:end.toISOString(),entity_ids:[...new Set(rooms.map(r=>r.mapping?.climateId).filter(Boolean))],include_start_time_state:true,significant_changes_only:false,minimal_response:false,no_attributes:false}):Promise.resolve({}),
      ]);
      if(request!==this._request)return;
      this._period=period;
      this._stats=result[0].status==="fulfilled"?result[0].value||{}:{};
      const targetHistory=result[3].status==="fulfilled"?result[3].value||{}:{};
      this._paired={};
      for(const room of rooms){const id=room.mapping?.climateId,unit=this._hass.states[id]?.attributes?.temperature_unit||this._hass.config?.unit_system?.temperature;
        if(id&&targetHistory[id])this._stats["target:"+room.id]=historicalTargets(targetHistory[id],+start,+end,unit);
        this._paired[room.id]=historicalComparison(this._stats,room,this._hass.states,period);
      }
      this._gas=result[1].status==="fulfilled"?result[1].value:null;
      this._capacity=result[2].status==="fulfilled"?Object.fromEntries((result[2].value?.rooms||[]).map(r=>[String(r.room_id),num(r.capacity_kw)])):{};
      const missing=["Recorder temperature/demand statistics","gas allocation","radiator capacity","older climate target history"].filter((_,i)=>result[i].status!=="fulfilled");
      this._error=missing.length?"Unavailable: "+missing.join(", "):"";
    }catch(e){if(request===this._request)this._error=String(e?.message||e);}
    finally{if(request===this._request){this._busy=false;this._render();}}
  }
  _rowsFor(room,key){
    const paired=["reference_temperature","target_temperature","temperature_discrepancy","temperature_deficit","temperature_spread","discrepancy_idle","discrepancy_active","heating_above_target"];
    if(paired.includes(key))return this._paired[room.id]?.[key]||[];
    return this._stats[room.metrics[key]?.entity_id]||[];
  }
  _mean(room,key){
    return periodMean(this._rowsFor(room,key),Date.parse(this._range?.start),
      Math.min(Date.parse(this._range?.end),Date.now()),this._period);
  }
  _cMean(room,key){
    const mean=this._mean(room,key).mean;
    return ["reference_temperature","target_temperature"].includes(key)?mean:celsius(mean,room.metrics[key]?.attributes?.unit_of_measurement);
  }
  _options(){
    return Object.values(this._hass.states).filter(s=>s.entity_id.startsWith("sensor.")&&
      s.attributes?.device_class==="temperature"&&["°C","°F","K"].includes(s.attributes?.unit_of_measurement)&&
      s.attributes?.tado_home_id==null).sort((a,b)=>nameOf(a).localeCompare(nameOf(b)));
  }
  _select(current,multiple=false){
    const s=element("select");s.multiple=multiple;
    if(multiple)s.size=4;
    else {const option=element("option","Automatic (Home Assistant Area)");option.value="";s.append(option);}
    const ids=new Set();
    for(const item of this._options()){
      const option=element("option",nameOf(item)+" ("+item.entity_id+")");option.value=item.entity_id;ids.add(item.entity_id);
      option.selected=multiple?current.includes(item.entity_id):current===item.entity_id;s.append(option);
    }
    for(const id of (multiple?current:[current]).filter(Boolean))if(!ids.has(id)){
      const option=element("option",id+" (not currently available)");option.value=id;option.selected=true;s.append(option);
    }
    return s;
  }
  async _save(room,primary,additional,excluded){
    this._mappingMessage="";try{
      await this._call("x_configure_temperature_reference",{room_id:Number(room.id),primary_sensor:primary,additional_sensors:additional,excluded_sensors:excluded});
      this._mappingMessage=primary?"Manual reference saved locally; no Tado settings changed.":"Automatic Area discovery restored; no Tado settings changed.";
    }catch(e){this._mappingMessage="Could not save: "+(e?.message||e);}
    this._render();
  }
  _chart(room){
    const wrap=element("div");
    const defs=[["temperature","Tado","#188eb8"],["reference_temperature","Independent","#36986a"],["target_temperature","Target","#ce7653"],["heating","Demand (%)","#987bc4"]];
    const lines=defs.map(([metric,label,color])=>{
      const id=room.metrics[metric]?.entity_id,unit=room.metrics[metric]?.attributes?.unit_of_measurement;
      return {metric,label,color,points:this._rowsFor(room,metric).map(r=>{
        const v=num(r.mean);return {t:time(r.start),v:["heating","reference_temperature","target_temperature"].includes(metric)?v:celsius(v,unit)};
      }).filter(p=>p.t!=null&&p.v!=null).sort((a,b)=>a.t-b.t)};
    }).filter(s=>s.points.length);
    if(!lines.length){wrap.append(element("p","No retained Recorder data for this period.","note"));return wrap;}
    const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg");svg.setAttribute("viewBox","0 0 520 220");svg.setAttribute("role","img");svg.setAttribute("aria-label","Historical room temperatures and demand");
    const draw=(tag,attrs,label)=>{const e=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,String(v)));if(label!=null)e.textContent=label;svg.append(e);};
    const temps=lines.filter(s=>s.metric!=="heating").flatMap(s=>s.points.map(p=>p.v));
    let low=temps.length?Math.floor(Math.min(...temps)-1):15,high=temps.length?Math.ceil(Math.max(...temps)+1):25;
    if(high-low<4)high=low+4;
    const start=Date.parse(this._range.start),end=Math.min(Date.parse(this._range.end),Date.now());
    const x=t=>36+Math.max(0,Math.min(1,(t-start)/Math.max(1,end-start)))*446;
    const y=(v,percent)=>185-(percent?v/100:(v-low)/(high-low))*158;
    for(let i=0;i<=4;i++){const yy=185-i*39.5;draw("line",{x1:36,x2:482,y1:yy,y2:yy,stroke:"currentColor",opacity:.15});draw("text",{x:30,y:yy+3,"font-size":10,"text-anchor":"end",fill:"currentColor"},fmt(low+(high-low)*i/4,"°"));draw("text",{x:490,y:yy+3,"font-size":10,fill:"currentColor"},String(i*25)+"%");}
    const gap=this._period==="hour"?1.6*3600000:this._period==="day"?1.6*86400000:40*86400000;
    for(const line of lines){
      let segment=[],last=null;
      const flush=()=>{if(segment.length>1)draw("polyline",{points:segment.join(" "),fill:"none",stroke:line.color,"stroke-width":2});else if(segment.length===1){const [cx,cy]=segment[0].split(",");draw("circle",{cx,cy,r:2,fill:line.color});}segment=[];};
      for(const p of line.points){if(last!=null&&p.t-last>gap)flush();segment.push(x(p.t)+","+y(p.v,line.metric==="heating"));last=p.t;}flush();
    }
    draw("text",{x:36,y:207,"font-size":11,fill:"currentColor"},new Date(start).toLocaleDateString());
    draw("text",{x:482,y:207,"font-size":11,"text-anchor":"end",fill:"currentColor"},new Date(end).toLocaleDateString());
    wrap.append(svg);const legend=element("div",null,"legend");
    for(const line of lines){const item=element("span",line.label);item.style.setProperty("--series",line.color);legend.append(item);}wrap.append(legend);
    return wrap;
  }
  _render(){
    if(!this._hass)return;const card=this._card();
    if(!this._enabled()){card.append(element("p","Enable optional household energy features to use optimisation.","note"));return;}
    card.append(element("p","Historical comparisons use aligned Recorder buckets and the current sensor selection, including data recorded before TadoX optimisation was installed. They are estimates from bucket means, not exact paired samples. Current readings are shown separately.","note"));
    const actions=element("div",null,"actions");const refresh=button(this._busy?"Loading…":"Refresh statistics",()=>this._load());refresh.disabled=this._busy;actions.append(refresh);card.append(actions);
    if(this._error)card.append(element("p",this._error,"error"));
    if(this._mappingMessage)card.append(element("p",this._mappingMessage,"note"));
    const rooms=this._rooms();
    if(!rooms.length){card.append(element("p","Waiting for Tado room diagnostics.","note"));return;}
    const tw=element("div",null,"table-wrap"),table=element("table"),head=element("tr");
    for(const h of ["Room","Tado °C","Ref. °C","Δ °C","Demand %","High %","Above %","Gas kWh","kWh/kW"])head.append(element("th",h));
    table.append(head);
    for(const room of rooms){
      const gas=rooms.filter(r=>r.name===room.name).length===1?totalGas(this._gas,room.name):null,cap=this._capacity[room.id];
      const row=element("tr"),delta=this._mean(room,"temperature_discrepancy").mean;
      const values=[room.name,fmt(this._cMean(room,"temperature")),fmt(this._cMean(room,"reference_temperature")),fmt(delta),fmt(this._mean(room,"heating").mean),fmt(this._mean(room,"high_demand").mean),fmt(this._mean(room,"heating_above_target").mean),fmt(gas),fmt(gas!=null&&cap>0?gas/cap:null)];
      for(const [i,v] of values.entries()){const cell=element("td",v);cell.dataset.label=["Room","Tado °C","Ref. °C","Δ °C","Demand %","High %","Above %","Gas kWh","kWh/kW"][i];row.append(cell);}table.append(row);
    }
    tw.append(table);card.append(tw);
    card.append(element("p","High = recorded ≥80% demand samples (new history only). Above = hourly mean demand ≥10% and reference > target +0.3°C; only shown for hourly ranges. Not burner runtime. Gas per kW uses current rated capacity.","note"));
    for(const room of rooms){
      const mapping=room.mapping||{primary:"",additional:[],mode:"automatic",sources:[],candidates:[],readings:{},valid:0};
      const mode=mapping.mode==="manual"?"Manual reference":mapping.sources.length?"Automatic · "+mapping.sources.length+" sensor(s)":"Automatic · no reference";
      const d=this._details(room.id,room.name+" · "+mode);
      const areaReasons={climate_entity_area:"Climate entity Area",tado_room_device_area:"Tado room device Area",physical_device_area:"Physical Tado device Area",exact_area_name:"Exact Area name match",shared_area:"Area shared by multiple Tado rooms; choose a manual reference or separate Areas",conflicting_device_areas:"Tado devices assigned to conflicting Areas",ambiguous_area_name:"Ambiguous Area name",no_area:"No matching HA Area",area_missing:"Area no longer exists"};
      d.append(element("p","HA Area: "+(mapping.area||"—")+" · "+(areaReasons[mapping.areaReason]||"Discovery pending"),"note"));
      d.append(element("p",mapping.mode==="manual"?"Manual primary is used; additional sources are for comparison.":"Automatic reference = median of available, fresh Area sensors. No mapping required.","note"));
      d.append(element("p","Valid readings: "+mapping.valid+"/"+mapping.sources.length+" · Current spread: "+fmt(mapping.spread," °C")+" · Historical mean spread: "+fmt(this._mean(room,"temperature_spread").mean," °C"),"note"));
      if(mapping.spread!=null&&mapping.spread>=1)d.append(element("p","Sensors differ by at least 1°C. Check their placement before using this reference to calibrate Tado.","note"));
      for(const id of mapping.sources){
        const state=this._hass.states[id],reading=mapping.readings[id];
        d.append(element("p",(nameOf(state)||id)+" · "+fmt(reading," °C")+(reading==null?" (stale or unavailable)":"")+(id===mapping.primary?" · manual primary":""),"note"));
      }
      if(mapping.mode==="manual"&&mapping.candidates.length)d.append(element("p","Area-discovered candidates: "+mapping.candidates.map(id=>nameOf(this._hass.states[id])||id).join(", "),"note"));
      const current=room.metrics.reference_temperature;
      const refNow=celsius(num(current?.state),current?.attributes?.unit_of_measurement),tadoNow=celsius(num(room.metrics.temperature?.state),room.metrics.temperature?.attributes?.unit_of_measurement);
      d.append(element("h3","Current measurements"));
      d.append(element("p","Reference: "+fmt(refNow," °C")+" · Tado: "+fmt(tadoNow," °C")+" · Δ: "+fmt(refNow!=null&&tadoNow!=null?tadoNow-refNow:null," °C"),"note"));
      d.append(element("h3","Selected period"));
      const delta=this._mean(room,"temperature_discrepancy"),deficit=this._mean(room,"temperature_deficit");
      d.append(element("p","Mean discrepancy: "+fmt(delta.mean," °C")+" · Mean deficit: "+fmt(deficit.mean," °C")+" · Comparison buckets: "+delta.count+" ("+this._period+")","note"));
      const idle=this._mean(room,"discrepancy_idle"),active=this._mean(room,"discrepancy_active");
      d.append(element("p","Tado minus reference while idle: "+fmt(idle.mean," °C")+" ("+idle.count+" buckets) · while demand ≥50%: "+fmt(active.mean," °C")+" ("+active.count+" buckets). Conditional hourly means, not exact durations.","note"));
      d.append(element("p","Mean target: "+fmt(this._cMean(room,"target_temperature")," °C"),"note"));
      if(delta.mean!=null&&delta.coveredHours>=24&&!(mapping.spread>=1)&&mapping.sources.length)d.append(element("p","Indicative offset adjustment: "+fmt(-delta.mean," °C")+" relative to the existing setting; verify sensor location and reference device before applying. Not an automatic recommendation.","note"));
      if(mapping.changed)d.append(element("p","Mapping last changed: "+new Date(mapping.changed).toLocaleString()+". A range crossing this date may include older reference mappings. Automatic source membership may also change over time.","note"));
      d.append(this._chart(room));
      const settings=element("details");settings.append(element("summary","Optional manual override"));
      const label=element("label","Reference selection");const primary=this._select(mapping.primary);label.append(primary);settings.append(label);
      const addLabel=element("label","Additional manual sensors (display only)");const additional=this._select(mapping.mode==="manual"?mapping.additional:[],true);addLabel.append(additional);settings.append(addLabel);
      const exclusions=element("div");exclusions.append(element("p","Exclude automatic sources (checked = excluded)","note"));
      const checks=[];for(const id of [...new Set([...(mapping.candidates||[]),...(mapping.excluded||[])])]){const label=element("label",null,"row"),input=element("input");input.type="checkbox";input.checked=(mapping.excluded||[]).includes(id);label.append(element("span",nameOf(this._hass.states[id])||id),input);checks.push([id,input]);exclusions.append(label);}
      if(mapping.filtered?.length)exclusions.append(element("p","Automatically filtered equipment/configuration: "+mapping.filtered.map(id=>nameOf(this._hass.states[id])||id).join(", "),"note"));
      settings.append(exclusions);
      const save=button("Save reference preference",async()=>{save.disabled=true;await this._save(room,primary.value,primary.value?[...additional.selectedOptions].map(o=>o.value):[],checks.filter(([,box])=>box.checked).map(([id])=>id));save.disabled=false;});
      settings.append(save);d.append(settings);card.append(d);
    }
    card.append(element("p","A sensor becomes unavailable after 90 minutes without a report. Automatic discovery follows registry changes on the next normal Tado poll. Historical comparisons are calculated on demand from current source membership; earlier room assignments and offsets may differ. Older target history is limited to recent ranges with retained climate state history; missing buckets stay blank. Review actual sensor placement before adjusting offsets.","note"));
  }
}
for(const [tag,klass] of [["tado-x-device-offset-card",DeviceOffsets],["tado-x-optimisation-card",Optimisation]]){
  if(!customElements.get(tag))customElements.define(tag,klass);
  if(!customElements.get(scoped(tag)))customElements.define(scoped(tag),class extends klass{});
}
