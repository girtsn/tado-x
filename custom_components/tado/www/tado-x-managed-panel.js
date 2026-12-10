/* Integration-managed tado X Heating panel.
 * Registered in HA's sidebar by panel_custom, no Lovelace YAML or
 * manual JS Resources configuration needed. Bundled JS cards are loaded
 * from the same integration's static routes on each HACS update.
 */
/* Each dependency must use the panel's manifest-version cache key.
 * Versioning only the entry module leaves its static imports cached.
 */
const XH_ASSET_VERSION=new URL(import.meta.url).searchParams.get("v")||"dev";
const XH_SCOPED_VERSION=(new URL(import.meta.url).searchParams.get("v")||"dev").replace(/\./g,"-");
const xhTag=name=>name+"-v"+XH_SCOPED_VERSION;

// Register the panel synchronously: asynchronous assets must never blank the sidebar.
let xhDatePicker=null;

class TadoXManagedHeatingPanel extends HTMLElement {
  constructor(){
    super();
    this.attachShadow({mode:"open"});
    this._hass=null;
    this._panel=null;
    this._narrow=false;
    this._tab="overview";
    this._cards=[];
    this._lastEnergy=null;
    this._initialized=false;
    this._dateRange=null;
    this._dateScope=null;
    this._dateProfile=null;
    this._dateSelection=null;
    this._assetsReady=false;
    this._assetsError="";
    this._assetPromise=null;
    this._assetRetries=0;
    this._connectionStatus=null;
  }
  set hass(value){
    this._hass=value;
    if(!this._assetsReady){
      this._ensureAssets();
      this._render();
      return;
    }
    if(value&&(this._syncDateRange()||!this._initialized)){
      this._render();
    }else{
      if(this._picker?.isConnected)this._picker.hass=value;
      const enabled=this._energyEnabled();
      if(enabled!==this._lastEnergy){
        this._render();
      }else{
        for(const card of this._cards)card.hass=value;
        if(this._connectionStatus)this._connectionStatus.hass=value;
      }
    }
  }
  set panel(value){
    const oldId=this._panel?.config?.config_entry;
    this._panel=value;
    // Versioned loader replaces the child component; no full-page reload.
    if(this._hass && oldId!==value?.config?.config_entry)this._render();
  }
  set narrow(value){this._narrow=Boolean(value);}
  set route(value){
    const requested=(value?.path||"").split("/").filter(Boolean)[0];
    const tab=["schedules","consumption","optimisation","meter-readings"].includes(requested)?requested:"overview";
    if(tab!==this._tab){
      this._tab=tab;
      if(this._hass)this._render();
    }
  }
  connectedCallback(){
    this._ensureAssets();
    if(this._hass && !this._initialized)this._render();
  }
  _ensureAssets(){
    if(this._assetsReady||this._assetPromise||!this.isConnected)return;
    this._assetsError="";
    const version=encodeURIComponent(XH_ASSET_VERSION);
    const retry=this._assetRetries?"&retry="+this._assetRetries:"";
    this._assetPromise=(async()=>{
      // The component has already been defined, so failed modules show an
      // actionable loading error instead of leaving the page empty.
      const picker=await import("./x-date-range-picker.js?v="+version+retry);
      await Promise.all([
        import("./x-connectivity-status.js?v="+version+retry),
        import("./x-settings-history-card.js?v="+version+retry),
        import("./x-presence-history-card.js?v="+version+retry),
        import("./x-schedule-card.js?v="+version+retry),
        import("./x-heating-energy-card.js?v="+version+retry),
        import("./x-room-diagnostics-card.js?v="+version+retry),
      ]);
      if(typeof picker.xhRestoreRange!=="function")
        throw new Error("Date picker did not export xhRestoreRange");
      xhDatePicker=picker;
      this._assetsReady=true;
    })().catch(err=>{
      this._assetsError="Could not load Heating dashboard modules (version "+
        XH_ASSET_VERSION+"): "+(err?.message||String(err));
    }).finally(()=>{
      this._assetPromise=null;
      if(this.isConnected&&this._hass)this._render();
    });
  }
  _syncDateRange(){
    const user=this._hass.user?.id;
    const entry=this._panel?.config?.config_entry;
    // localStorage is origin-scoped. Keep selections separate by account and Tado entry.
    const scope=user&&entry?"tado-x.heating.date-range.v1:"+JSON.stringify([user,entry]):null;
    const profile=JSON.stringify([xhDatePicker.xhZone(this._hass),
      xhDatePicker.xhFirstWeekday(this._hass)]);
    if(scope!==this._dateScope){
      this._dateScope=scope;
      this._dateSelection=null;
      if(scope){
        try{this._dateSelection=JSON.parse(localStorage.getItem(scope));}
        catch(_){ /* Storage may be disabled or contain an obsolete value. */ }
      }
      this._dateRange=null;
    }
    if(this._dateRange&&profile===this._dateProfile)return false;
    this._dateProfile=profile;
    this._dateRange=xhDatePicker.xhRestoreRange(this._dateSelection,this._hass);
    return true;
  }
  _setDateRange(range){
    this._dateRange=range;
    this._dateSelection=xhDatePicker.xhSelection(range,this._hass);
    if(this._dateScope){
      try{localStorage.setItem(this._dateScope,JSON.stringify(this._dateSelection));}
      catch(_){ /* The current selection still works without browser storage. */ }
    }
    for(const card of this._cards){
      if("dateRange" in card)card.dateRange=range;
    }
  }
  _renderAssetStatus(){
    const root=this.shadowRoot;
    root.replaceChildren();
    const container=this._element("div");
    container.style.cssText="padding:24px;font:inherit;color:var(--primary-text-color)";
    container.append(this._element("h2","tado X Heating"));
    container.append(this._element("p",this._assetsError||
      "Loading Heating dashboard modules…"));
    if(this._assetsError){
      const retry=this._element("button","Retry loading");
      retry.type="button";
      retry.addEventListener("click",()=>{
        this._assetRetries++;
        this._ensureAssets();
        this._renderAssetStatus();
      });
      container.append(retry);
    }
    root.append(container);
  }
  _energyEnabled(){
    if(!this._hass)return false;
    // Detect the integration option's read-only binary sensor by its
    // attributes, not by a changeable Home Assistant entity_id.
    return Object.entries(this._hass.states).some(([id,state])=>
      id.startsWith("binary_sensor.") &&
      state.attributes?.feature==="household_vaillant_mypyllant_gas_allocation" &&
      (!this._panel?.config?.home_id ||
       String(state.attributes?.tado_home_id)===String(this._panel.config.home_id)) &&
      state.state==="on"
    );
  }
  _element(tag,text,cls){
    const el=document.createElement(tag);
    if(text!==undefined && text!==null)el.textContent=text;
    if(cls)el.className=cls;
    return el;
  }
  _card(type,title){
    const el=document.createElement(xhTag(type));
    el.setConfig({title,config_entry:this._panel?.config?.config_entry,
      home_id:this._panel?.config?.home_id,
      shared_date_range:this._tab!=="schedules",
      shared_connection_status:true});
    if(this._tab!=="schedules" && "dateRange" in el)el.dateRange=this._dateRange;
    el.hass=this._hass;
    this._cards.push(el);
    return el;
  }
  _navigate(tab){
    if(tab===this._tab)return;
    this._tab=tab;
    window.history.pushState(null,"",tab==="overview"
      ?"/tado-x-heating":"/tado-x-heating/"+tab);
    this._render();
  }
  _mobileMenuButton(){
    // A custom panel owns its header on narrow screens; HA does not supply one.
    const button=document.createElement("button");
    button.type="button";
    button.className="ha-mobile-menu";
    button.title="Open Home Assistant menu";
    button.setAttribute("aria-label","Open Home Assistant menu");
    const icon=document.createElement("ha-icon");
    icon.setAttribute("icon","mdi:menu");
    icon.setAttribute("aria-hidden","true");
    button.append(icon);
    button.addEventListener("click",()=>this.dispatchEvent(
      new Event("hass-toggle-menu",{bubbles:true,composed:true})
    ));
    return button;
  }
  _render(){
    if(!this._hass || !this.isConnected)return;
    if(!this._assetsReady){this._renderAssetStatus();return;}
    this._syncDateRange();
    const enabled=this._energyEnabled();
    this._lastEnergy=enabled;
    if(!enabled && ["consumption","optimisation"].includes(this._tab))this._tab="overview";
    this._initialized=true;
    this._cards=[];
    this._picker=null;
    this._connectionStatus=null;
    const root=this.shadowRoot;root.replaceChildren();
    const style=this._element("style");
    style.textContent=[
      ":host{display:block;box-sizing:border-box;font-family:var(--primary-font-family,Roboto,Arial,sans-serif);color:var(--primary-text-color)}",
      "*{box-sizing:border-box}",
      ".ha-mobile-menu{display:none;align-items:center;justify-content:center;width:40px;height:40px;flex:0 0 40px;padding:8px;border:0;border-radius:50%;background:transparent;color:inherit;cursor:pointer}",
      ".ha-mobile-menu:focus-visible{outline:2px solid var(--primary-color,#03a9f4);outline-offset:2px}",
      ".heading-group{display:flex;align-items:center;gap:10px;min-width:0}",
      "@media(max-width:870px){.ha-mobile-menu{display:inline-flex}}",
      ".shell{max-width:1300px;margin:0 auto;padding:16px 18px 30px}",
      ".header{display:flex;gap:14px;align-items:center;justify-content:space-between;flex-wrap:wrap;margin:0 0 15px}",
      ".title{font-size:24px;font-weight:600;margin:0}",
      ".subtitle{font-size:13px;color:var(--secondary-text-color,#777);margin:5px 0 0}",
      ".tabs{display:flex;flex-wrap:wrap;gap:7px;border-bottom:1px solid var(--divider-color,#ddd);padding-bottom:10px}",
      ".tab{background:transparent;color:var(--primary-text-color);padding:10px 15px;border-radius:9px;border:1px solid var(--divider-color,#ccc);cursor:pointer;font:inherit}",
      ".tab.selected{background:var(--primary-color,#1976d2);color:white;border-color:var(--primary-color,#1976d2)}",
      ".layout{display:grid;grid-template-columns:minmax(0,2fr) minmax(270px,1fr);gap:15px;margin-top:16px;align-items:start}",
      ".layout.single{grid-template-columns:minmax(0,1fr)}",
      ".stack{display:grid;gap:15px;min-width:0}",
      ".text-card{background:var(--card-background-color,var(--ha-card-background,#fff));border:1px solid var(--divider-color,#ddd);padding:18px;border-radius:12px;line-height:1.55}",
      ".text-card h2{font-size:17px;font-weight:600;margin:0 0 10px}",
      ".text-card p{font-size:13px;margin:8px 0;color:var(--secondary-text-color,#666)}",
      ".text-card ul{margin:8px 0 0;padding-left:20px;font-size:13px}",
      ".foot{font-size:12px;color:var(--secondary-text-color,#777);margin-top:15px}",
      "@media(max-width:850px){.layout{grid-template-columns:minmax(0,1fr)}.shell{padding:12px}}"
    ].join("\n");
    root.append(style);
    const shell=this._element("div",null,"shell");
    const header=this._element("header",null,"header");
    const title=this._element("div");
    title.append(this._element("h1","Heating","title"));
    title.append(this._element("p","tado X · Integration-managed view","subtitle"));
    const headingGroup=this._element("div",null,"heading-group");
    headingGroup.append(this._mobileMenuButton(),title);
    header.append(headingGroup);
    shell.append(header);
    const tabs=this._element("nav",null,"tabs");
    const links=[["Overview","overview"]];
    if(enabled)links.push(["Consumption","consumption"],["Optimisation","optimisation"]);
    links.push(["Schedules","schedules"],["Meter readings","meter-readings"]);
    for(const [name,key] of links){
      const button=this._element("button",name,"tab"+(this._tab===key?" selected":""));
      button.type="button";
      button.setAttribute("aria-current",this._tab===key?"page":"false");
      button.addEventListener("click",()=>this._navigate(key));
      tabs.append(button);
    }
    shell.append(tabs);
    this._connectionStatus=this._element(xhTag("tado-x-connectivity-status"));
    this._connectionStatus.homeId=this._panel?.config?.home_id;
    this._connectionStatus.hass=this._hass;
    shell.append(this._connectionStatus);

    if(this._tab!=="schedules"){
      const picker=this._element(xhTag("tado-x-date-range-picker"));
      picker.hass=this._hass;
      picker.range=this._dateRange;
      this._picker=picker;
      picker.addEventListener("date-range-changed",event=>{
        this._setDateRange(event.detail);
      });
      shell.append(picker);
    }
    if(this._tab==="overview"){
      const layout=this._element("main",null,"layout");
      const main=this._element("div",null,"stack");
      main.append(this._card("tado-x-presence-history-card",
        "Home/Away control and presence history"));
      main.append(this._card("tado-x-settings-history-card",
        "Heating flow, hot water and outside temperature"));
      main.append(this._card("tado-x-device-offset-card",
        "Temperature measurement and device offsets"));
      layout.append(main);
      const aside=this._element("aside",null,"stack");
      const info=this._element("div",null,"text-card");
      info.append(this._element("h2","Whole-home heating controls"));
      info.append(this._element("p",
        "Use the heating card for Heating Off, Resume Schedules, Eco Boost and Top Boost. Each action requests confirmation. Boost recovery remains scheduled after a Home Assistant restart."));
      const more=this._element("ul");
      for(const item of [
        "Flow adaptation and hot-water temperature are tado X features",
        "Room override status comes from tado room state readback",
        "Home/Away history compares Tado selected mode, Tado effective presence and HA Home Presence",
        "Heating setpoint charts use Home Assistant Recorder"
      ])more.append(this._element("li",item));
      info.append(more);
      aside.append(info);
      if(enabled){
        const note=this._element("div",null,"text-card");
        note.append(this._element("h2","Optional Vaillant comparison"));
        note.append(this._element("p",
          "The gas-input allocation is specific to installations with configured myPyllant data and radiator capacities. Historical hours reconstructed from daily totals are provisional estimates."));
        aside.append(note);
      }
      layout.append(aside);
      shell.append(layout);
    }else if(this._tab==="meter-readings"){
      const card=this._element("section",null,"text-card");
      card.append(this._element("h2","Energy IQ meter readings"));
      card.append(this._element("p","Actual provider recordings, not estimated gas consumption. Select a period above and load history. Unit is shown only when supplied by Tado."));
      const actions=this._element("div",null,"tabs");
      const load=this._element("button","Load history","tab"),download=this._element("button","Download JSON","tab");
      const status=this._element("p",""),output=this._element("div");
      actions.append(load,download);card.append(actions,status,output);
      const civil=(v)=>new Intl.DateTimeFormat("sv-SE",{timeZone:"Europe/Brussels",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(v));
      const fetch=async(exporting)=>{
        load.disabled=download.disabled=true;status.textContent=exporting?"Preparing JSON export…":"Retrieving Energy IQ recordings…";output.replaceChildren();
        try{
          const entry=this._panel?.config?.config_entry;
          if(!entry)throw Error("Tado home not selected");
          const range=this._dateRange||{};
          const start=range.start||range.start_time,end=range.end||range.end_time;
          if(!start||!end)throw Error("Select a valid period");
          const first=civil(start),last=civil(new Date(new Date(end).getTime()-1));
          const response=await this._hass.callWS({type:"call_service",domain:"tado",service:"eiq_meter_history",service_data:{config_entry:entry},return_response:true});
          const data=response.response;
          if(!Array.isArray(data?.records))throw Error("Unexpected Energy IQ response");
          const records=data.records.filter(r=>r.date>=first&&r.date<=last);
          const table=this._element("table");table.style.cssText="width:100%;text-align:left;border-collapse:collapse;font-size:14px";
          const head=this._element("tr");for(const value of ["Date","Cumulative reading","Unit"])head.append(this._element("th",value));table.append(head);
          for(const row of records){const tr=this._element("tr");for(const value of [row.date,row.reading,row.unit||"Not supplied"])tr.append(this._element("td",value));table.append(tr);}
          output.append(table);status.textContent=records.length+" recordings in "+first+" – "+last;
          if(exporting){
            const filename="tado-energy-iq_"+first+"_to_"+last+".json";
            const payload={schema_version:1,integration:"tado",integration_version:XH_ASSET_VERSION,source:data.source,period:{start_date:first,end_date:last},observed_at:data.observed_at,records};
            const url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:"application/json"}));
            const a=this._element("a");a.href=url;a.download=filename;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);status.textContent="Download started: "+filename;
          }
        }catch(e){status.textContent="Energy IQ history failed: "+(e?.message||"Unknown error");}
        finally{load.disabled=download.disabled=false;}
      };
      load.onclick=()=>fetch(false);download.onclick=()=>fetch(true);
      shell.append(card);
    }else if(enabled && ["consumption","optimisation"].includes(this._tab)){
      const layout=this._element("main",null,"layout single");
      layout.append(this._tab==="consumption"
        ?this._card("tado-x-heating-energy-card","Estimated Vaillant heating-gas allocation by room")
        :this._card("tado-x-optimisation-card","Heating optimisation by room"));
      shell.append(layout);
    }else{
      const layout=this._element("main",null,"layout single");
      layout.append(this._card("tado-x-schedule-card",
        "tado X weekly room heating programmes"));
      shell.append(layout);
    }
    shell.append(this._element("p",
      "This sidebar panel updates with HACS. It does not modify existing user-created dashboards, automations or helpers.",
      "foot"));
    root.append(shell);
  }
}
if(!customElements.get("tado-x-managed-heating-panel"))
  customElements.define("tado-x-managed-heating-panel",TadoXManagedHeatingPanel);
if(!customElements.get(xhTag("tado-x-managed-heating-panel")))
  customElements.define(xhTag("tado-x-managed-heating-panel"),
    class extends TadoXManagedHeatingPanel {});
