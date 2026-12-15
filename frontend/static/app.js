/* MedSetu frontend. API routes are configurable below; demo responses are clearly labelled. */
(() => {
  "use strict";
  const API_BASE = ""; // Same-origin FastAPI. Set to e.g. "http://127.0.0.1:8000" if needed.
  const API = {
    search: ["/api/compare", "/compare", "/api/search", "/search"],
    ocr: ["/api/ocr", "/ocr", "/api/prescription/ocr"],
    kendras: ["/api/kendras", "/kendras", "/api/locator"],
    health: ["/health", "/api/health"]
  };
  const $ = (s, root=document) => root.querySelector(s);
  const $$ = (s, root=document) => [...root.querySelectorAll(s)];
  const money = n => Number.isFinite(Number(n)) ? "₹" + Number(n).toLocaleString("en-IN",{maximumFractionDigits:2}) : "Not available";
  const safe = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  function renderBrandPricePanel(payload) {
    const decoded=(payload?.results||[]).map(item=>{try{return {label:item.label||item.tool,data:JSON.parse(item.data||"{}")};}catch{return {label:item.label||item.tool,data:null};}});
    const search=decoded.find(x=>Array.isArray(x.data?.brands))?.data;
    const detail=decoded.find(x=>Array.isArray(x.data?.results))?.data;
    const brands=[];
    const add=(brand,company,molecules,packs,page)=>{const key=String(brand||"").toLowerCase()+"|"+String(company||"").toLowerCase();if(!brand||brands.some(x=>x.key===key))return;brands.push({key,brand,company,molecules:Array.isArray(molecules)?molecules:[],packs:Array.isArray(packs)?packs:[],page});};
    (search?.brands||[]).forEach(b=>add(b.brand,b.company,b.molecules,b.packs,b.page));
    (detail?.results||[]).forEach(b=>add(b.brand,b.company,(b.compositions||[]).map(x=>x.composition).filter(Boolean),b.packs,b.page));
    const cards=brands.map(b=>{const packs=b.packs.map(p=>{if(typeof p==="string")return `<span class="brand-pack-chip">${safe(p)}</span>`;if(typeof p==="number")return `<span class="brand-pack-chip">${safe(p)} listed packs</span>`;const pack=p.pack||p.pack_size||p.size||"Pack";const price=p.mrp_inr??p.price??p.mrp;return `<span class="brand-pack-chip">${safe(pack)}${price!==undefined?" · "+money(price):""}</span>`;}).join("");return `<article class="brand-price-card"><div class="brand-price-card-top"><div><span class="brand-card-kicker">BRANDED MEDICINE</span><h4>${safe(b.brand)}</h4></div><span class="brand-card-icon">Rx</span></div><p class="brand-company">${safe(b.company||"Manufacturer not listed")}</p>${b.molecules.length?`<div class="brand-composition"><span>Composition listed</span><strong>${safe(b.molecules.join(" + "))}</strong></div>`:""}${packs?`<div class="brand-pack-list"><span>Pack information</span><div>${packs}</div></div>`:""}<span class="brand-record-note">NPPA-derived record</span></article>`;}).join("");
    return `<section class="brand-price-panel"><div class="brand-panel-heading"><div class="brand-panel-icon">₹</div><div><span class="brand-panel-eyebrow">BRAND PRICE DATABASE</span><h3>Branded medicines found</h3><p>${brands.length} matching brand record${brands.length===1?"":"s"} for “${safe(payload?.query||"your search")}”</p></div></div>${cards?`<div class="brand-price-grid">${cards}</div>`:`<div class="brand-empty">No structured brand records were returned. Try another brand spelling or generic name.</div>`}<div class="brand-source-foot"><span>ⓘ</span><p>Source: Counterfoil's NPPA-derived company filings. MRP is not a live pharmacy selling price or stock confirmation. Check exact composition, strength, dosage form and pack before comparing alternatives.</p></div></section>`;
  }
  const getStore = () => { try { return JSON.parse(localStorage.getItem("medsetu_medicines") || "[]"); } catch { return []; } };
  const setStore = list => { try { localStorage.setItem("medsetu_medicines", JSON.stringify(list)); } catch {} };
  let medicines = getStore(), editingId = null, lastResult = null, toastTimer;
  const toast = msg => { const el=$("#toast"); el.textContent=msg; el.classList.add("show"); clearTimeout(toastTimer); toastTimer=setTimeout(()=>el.classList.remove("show"),3000); };
  const go = page => {
    $$(".page").forEach(p=>p.classList.toggle("active",p.id==="page-"+page));
    $$(".nav-item").forEach(b=>b.classList.toggle("active",b.dataset.page===page));
    const label=({home:"Overview",search:"Compare medicine","my-medicines":"My medicines",kendra:"Find a Kendra",safety:"Safety guide"})[page]||"Overview";
    $("#page-crumb").textContent=label;
    $("#sidebar").classList.remove("open");
    window.scrollTo({top:0,behavior:"smooth"});
    if(page==="my-medicines") renderMedicines();
    if(page==="home") renderSavings();
    if(page==="kendra") setMapStatus("Google Maps is ready. Enter a city or PIN code to search.");
  };
  $$("[data-page]").forEach(el=>el.addEventListener("click",e=>{e.preventDefault();go(el.dataset.page); if(el.dataset.focusUpload==="true") setTimeout(()=>$("#prescription-file").click(),150);}));
  $("#mobile-menu").addEventListener("click",()=>$("#sidebar").classList.toggle("open"));
  $("#safety-top").addEventListener("click",()=>go("safety"));
  $("#clear-query").addEventListener("click",()=>{ $("#medicine-query").value=""; $("#medicine-query").focus(); });
  $$("[data-clear]").forEach(b=>b.addEventListener("click",()=>{const i=$("#"+b.dataset.clear);i.value="";i.focus();}));
  $("#clear-kendra").addEventListener("click",()=>{$("#kendra-location").value="";$("#kendra-location").focus();});
  $$("[data-query]").forEach(b=>b.addEventListener("click",()=>{const q=b.dataset.query;$("#medicine-query").value=q;$("#medicine-query-secondary").value=q;go("search");runSearch(q);}));
  $("#search-form").addEventListener("submit",e=>{e.preventDefault();const q=$("#medicine-query").value.trim();$("#medicine-query-secondary").value=q;go("search");runSearch(q);});
  $("#search-form-secondary").addEventListener("submit",e=>{e.preventDefault();const q=$("#medicine-query-secondary").value.trim();$("#medicine-query").value=q;runSearch(q);});
  const setSearchState=(title,desc)=>{$("#result-panel").hidden=true;$("#search-state").hidden=false;$("#search-state").innerHTML=`<div class="empty-illustration"><span>⌕</span></div><h2>${safe(title)}</h2><p>${safe(desc)}</p>`;};
  async function fetchCandidates(paths, options) {
    let lastError;
    for(const path of paths) {
      try {
        const res=await fetch(API_BASE+path,options);
        if(res.status===404||res.status===405) continue;
        if(!res.ok) { lastError=new Error("Request failed ("+res.status+")"); continue; }
        return {data:await res.json(),path};
      } catch(err) { lastError=err; }
    }
    throw lastError||new Error("No compatible API endpoint found");
  }
  function normalizeResult(data, query) {
    const d=data?.result||data?.data||data?.medicine||data;
    return {
      query,
      name:d.name||d.brand_name||d.medicine_name||d.input_name||query,
      composition:d.composition||d.salt_composition||d.active_ingredients||d.generic_name||"Not provided by the connected dataset",
      strength:d.strength||d.dosage_strength||"",
      form:d.form||d.dosage_form||"",
      manufacturer:d.manufacturer||d.brand||"",
      brandPrice:d.brand_price??d.current_price??d.price??d.mrp??null,
      genericName:d.generic_name||d.alternative_name||d.generic_medicine||d.candidate?.name||"",
      genericComposition:d.generic_composition||d.candidate?.composition||"",
      genericPrice:d.generic_price??d.alternative_price??d.candidate?.price??null,
      alternatives:Array.isArray(d.alternatives)?d.alternatives:[],
      saving:d.saving??d.savings??null,
      verdict:d.verdict||d.safety_verdict||d.status||"not_enough_data",
      reason:d.reason||d.explanation||d.message||"The available data does not establish whether a change is appropriate.",
      confidence:d.confidence??null,
      source:d.source||d.data_source||"",
      dataStatus:d.data_status||"",
      sourceUrl:d.source_url||"",
      packSize:d.pack_size||"",
      isDemo:String(d.data_status||"").toUpperCase()==="DEMO_ONLY",
      isCandidate:String(d.data_status||"").toUpperCase()==="SOURCE_BACKED_CANDIDATE",
      isPmbi:String(d.data_status||"").toUpperCase()==="PMBI_CATALOGUE",
      pmbiNppaUrl:d.nppa_url||"", brandMatchCount:d.brand_match_count??0,
      pmbiDrugCode:d.pmbi_drug_code||"", pmbiPackMrp:d.pmbi_pack_mrp??null,
      pmbiPerUnitMrp:d.pmbi_per_unit_mrp??null, brandPackMrp:d.brand_pack_mrp??null,
      brandPerUnitMrp:d.brand_per_unit_mrp??null, brandMrpDate:d.brand_mrp_date||"",
      pmbiResearchMrp:d.pmbi_research_mrp??null, pmbiResearchDate:d.pmbi_research_date||"",
      verificationStatus:d.verification_status||"", clinicalNote:d.clinical_note||"",
      brandPriceSource:d.brand_price_source||"", priceBasis:d.price_basis||"",
      sourceType:d.source_type||"", confidenceLevel:d.confidence_level||""
    };
  }
  function demoResult(query) {
    const q=query.toLowerCase();
    const samples=[
      {keys:["dolo","paracetamol","crocin"],name:"Dolo 650 (sample)",composition:"Paracetamol 650 mg",strength:"650 mg",form:"Tablet",brandPrice:30,genericName:"Paracetamol 650 mg (sample entry)",genericComposition:"Paracetamol 650 mg",genericPrice:10,verdict:"ask_doctor",reason:"This is illustrative sample data only. Confirm the exact product, current price and suitability with a pharmacist."},
      {keys:["thyronorm","thyroxine"],name:"Thyronorm 100 mcg (sample)",composition:"Thyroxine 100 mcg",strength:"100 mcg",form:"Tablet",brandPrice:160,genericName:"No alternative confirmed",genericComposition:"",genericPrice:null,verdict:"ask_doctor",reason:"Thyroid medicines may require consistency and monitoring. Ask your prescriber before any brand change."},
      {keys:["augmentin"],name:"Augmentin 625 (sample)",composition:"Amoxicillin 500 mg + Clavulanic acid 125 mg",strength:"500/125 mg",form:"Tablet",brandPrice:220,genericName:"Combination entry not verified",genericComposition:"",genericPrice:null,verdict:"ask_doctor",reason:"Combination ingredients and ratio must match exactly. This sample does not confirm an interchangeable product."}
    ];
    const found=samples.find(x=>x.keys.some(k=>q.includes(k)));
    return {...(found||{name:query+" (demo lookup)",composition:"No verified composition in demo mode",strength:"",form:"",brandPrice:null,genericName:"No verified equivalent found",genericComposition:"",genericPrice:null,verdict:"not_enough_data",reason:"This frontend is running without a connected medicine API. No reliable match can be established."}),query,isDemo:true,source:"Illustrative demo catalogue — not for treatment decisions"};
  }
  async function runSearch(query) {
    if(!query) return;
    $("#search-state").hidden=false;$("#result-panel").hidden=true;
    $("#search-state").innerHTML='<div class="empty-illustration"><span>⌕</span></div><h2>Checking available information…</h2><p>Searching the connected medicine catalogue. Please wait.</p>';
    try {
      const response=await fetchCandidates(API.search,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query,medicine_name:query,medicine:query})});
      lastResult=normalizeResult(response.data,query); lastResult.apiPath=response.path;
      try { const priceResponse=await fetch("/api/brand-search?q="+encodeURIComponent(query)); if(priceResponse.ok) lastResult.brandPriceData=await priceResponse.json(); else lastResult.brandPriceError="The free brand-price source is temporarily unavailable."; } catch { lastResult.brandPriceError="The free brand-price source could not be reached."; }
      renderResult(lastResult);
    } catch(err) {
      lastResult=demoResult(query);renderResult(lastResult);
      toast("API not connected — showing clearly labelled sample data.");
    }
  }
  function verdictMeta(v) {
    const s=String(v||"").toLowerCase().replace(/[\s-]+/g,"_");
    if(s.includes("safe")||s.includes("potential_match")||s==="match")return ["Potential match","verdict-green"];
    if(s.includes("do_not")||s.includes("unsafe")||s.includes("reject"))return ["Do not switch","verdict-red"];
    if(s.includes("ask")||s.includes("doctor")||s.includes("caution")||s.includes("review"))return ["Ask a professional","verdict-amber"];
    return ["Not enough data","verdict-grey"];
  }
  function renderResult(r) {
    $("#search-state").hidden=true;const panel=$("#result-panel");panel.hidden=false;
    const [verdict,cls]=verdictMeta(r.verdict);
    const priceAvailable=r.brandPrice!==null&&r.brandPrice!==""&&r.brandPrice!==undefined;
    const altAvailable=r.genericPrice!==null&&r.genericPrice!==""&&r.genericPrice!==undefined;
    const saving= r.saving!==null&&r.saving!==undefined ? Number(r.saving) : (priceAvailable&&altAvailable ? Number(r.brandPrice)-Number(r.genericPrice):null);
    const sourceLine=r.isDemo?"DEMO ONLY · Fictional test data; not verified market data":(r.isCandidate?"SOURCE-BACKED CANDIDATE · Review required":(r.source?"Source: "+r.source:"Connected API result"));
    panel.innerHTML=`<div class="result-shell">
      <div class="result-head"><div><span class="tag">${r.isDemo?"DEMO DATA — NOT VERIFIED":(r.isCandidate?"SOURCE-BACKED CANDIDATE — REVIEW REQUIRED":(r.dataStatus==="VERIFIED_SOURCE"?"OFFICIAL SOURCE RECORD":"MEDICINE RESULT"))}</span><h2>${safe(r.name)}</h2><p>${safe([r.strength,r.form,r.packSize].filter(Boolean).join(" · ")||"Details as returned by available data")}</p></div><div class="result-actions"><span class="verdict-badge ${cls}">${safe(verdict)}</span><button class="btn btn-outline" id="save-result">＋ Save to my medicines</button></div></div>
      <div class="result-body"><div class="result-grid">
        <div class="result-box"><h3>Medicine details</h3><div class="data-line"><span>Composition</span><strong>${safe(r.composition||"Not available")}</strong></div><div class="data-line"><span>${r.isDemo?"Demo manufacturer":"Manufacturer / brand"}</span><strong>${safe(r.manufacturer||"Not available")}</strong></div><div class="data-line"><span>Dosage form</span><strong>${safe(r.form||"Not available")}</strong></div></div>
        <div class="result-box"><h3>Price comparison</h3><div class="data-line"><span>${r.isDemo?"Illustrative demo price":(r.isCandidate?"Brand MRP per unit":(r.dataStatus==="VERIFIED_SOURCE"?"Official listed MRP":"Selected brand price"))}</span><strong>${priceAvailable?money(r.brandPrice):"Not available"}</strong></div><div class="data-line"><span>Lowest other listed entry</span><strong>${safe(r.genericName||"Not listed")}</strong></div><div class="data-line"><span>${r.isCandidate?"PMBI MRP per unit":"Other entry price"}</span><strong>${altAvailable?money(r.genericPrice):"Not available"}</strong></div>${saving!==null&&Number.isFinite(saving)&&saving>0?`<div class="saving-banner"><span class="saving-icon">↗</span><div><strong>${money(saving)}</strong><small>Illustrative price difference only · verify pack size and current price</small></div></div>`:"<p class='result-foot'>Price difference appears only when another listed entry has a price.</p>"}</div>
      </div>
       ${r.isCandidate?`<div class="source-compare-grid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px;margin:18px 0">
 <section class="result-box" style="border:2px solid #16834a;background:#effaf3;border-radius:14px;padding:18px">
 <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap"><span style="font-weight:800;color:#126b3b">🟢 JAN AUSHADHI · PMBI</span><span class="tag" style="background:#d8f3e2;color:#126b3b">GENERIC MEDICINE</span></div>
 <h3 style="margin:12px 0 6px;color:#126b3b">Jan Aushadhi price</h3>
 <div class="data-line"><span>Generic formulation</span><strong>${safe(r.composition||r.name)}</strong></div>
 <div class="data-line"><span>PMBI drug code</span><strong>${safe(r.pmbiDrugCode||"Not listed")}</strong></div>
 <div class="data-line"><span>Pack size</span><strong>${safe(r.packSize.split(" · ")[0]||"Not listed")}</strong></div>
 <div class="data-line"><span>Pack MRP</span><strong style="font-size:1.2rem;color:#126b3b">${money(r.pmbiPackMrp)}</strong></div>
 <p class="result-foot">Source: uploaded PMBI product catalogue. This is the listed Jan Aushadhi MRP, not a live store-stock check.</p>
 </section>
 <section class="result-box" style="border:2px solid #2563eb;background:#eff6ff;border-radius:14px;padding:18px">
 <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap"><span style="font-weight:800;color:#1d4ed8">🔵 BRANDED MEDICINE</span><span class="tag" style="background:#dbeafe;color:#1d4ed8">PRIVATE BRAND</span></div>
 <h3 style="margin:12px 0 6px;color:#1d4ed8">${safe(r.name)}</h3>
 <div class="data-line"><span>Manufacturer</span><strong>${safe(r.manufacturer||"Not listed")}</strong></div>
 <div class="data-line"><span>Pack size</span><strong>${safe(r.packSize.split(" · ")[1]||"Not listed")}</strong></div>
 <div class="data-line"><span>Brand pack MRP</span><strong style="font-size:1.2rem;color:#1d4ed8">${money(r.brandPackMrp)}</strong></div>
 <div class="data-line"><span>MRP date</span><strong>${safe(r.brandMrpDate||"Not specified")}</strong></div>
 <p class="result-foot">Brand listing from the supplied source record. Confirm the current physical pack label before purchase.</p>
 </section>
 </div>
 <div class="result-box candidate-specs"><h3>🔎 You searched for a brand — compare with Jan Aushadhi</h3>
 <div class="data-line"><span>Jan Aushadhi / PMBI per unit</span><strong style="color:#126b3b">${money(r.genericPrice)}</strong></div>
 <div class="data-line"><span>Branded medicine per unit</span><strong style="color:#1d4ed8">${money(r.brandPrice)}</strong></div>
 <div class="data-line"><span>Difference per unit</span><strong>${saving!==null&&Number.isFinite(saving)?money(saving):"Not available"}</strong></div>
 <div class="data-line"><span>Price comparison basis</span><strong>${safe(r.priceBasis||"Per-unit MRP")}</strong></div>
 <p class="result-foot"><strong>Verification:</strong> ${safe(r.verificationStatus||"Exact pack label verification pending")}</p>
 <p class="result-foot">${safe(r.clinicalNote||"Price comparison only; not evidence of therapeutic interchangeability.")}</p>
 <p class="result-foot">Brand price provenance: ${safe(r.brandPriceSource||"Not provided")}. PMBI file supplied 11 Dec 2026; prices are not live stock or checkout prices.</p></div>`:""}

      ${r.isPmbi?'<div class="result-box candidate-specs"><h3>Jan Aushadhi catalogue record</h3><div class="data-line"><span>PMBI Drug Code</span><strong>'+safe(r.pmbiDrugCode||"Not listed")+'</strong></div><div class="data-line"><span>PMBI pack size</span><strong>'+safe(r.packSize||"Not listed")+'</strong></div><div class="data-line"><span>PMBI listed pack MRP</span><strong>'+money(r.pmbiPackMrp)+'</strong></div><div class="data-line"><span>NPPA brand records matching</span><strong>'+String(r.brandMatchCount||0)+'</strong></div><p class="result-foot">Brand-price records are searched through MedSetu backend. A text match is a shortlist, not proof of clinical equivalence.</p></div>':''}
      ${r.brandPriceData?renderBrandPricePanel(r.brandPriceData):(r.brandPriceError?`<div class="result-box"><h3>Brand-price lookup</h3><p class="result-foot">${safe(r.brandPriceError)} Existing MedSetu catalogue results remain available; try again later.</p></div>`:"")}
      ${r.alternatives?.length?`<div class="result-box alternative-list"><h3>${r.isCandidate?"Lower-price Jan Aushadhi option (PMBI) — review required":(r.isPmbi?"Potential NPPA-source brand matches":(r.dataStatus==="VERIFIED_SOURCE"?"Other source-verified listed products":"Other demo catalogue entries — not verified alternatives"))}</h3><p class="result-foot">${r.isCandidate?"Lower-cost Jan Aushadhi catalogue options linked to the branded medicine you searched. Check exact ingredients, strength, release type, dosage form and pack size; this is a price lead, not confirmation of an interchangeable medicine.":(r.isPmbi?"Potential text matches from source-documented NPPA records. Check exact ingredients, strength, release type, dosage form and pack label manually; this shortlist does not establish clinical equivalence.":"Fictional test entries grouped by composition, strength and dosage form. Their manufacturers and prices are not verified real-world listings and must not be used for purchase decisions.")}</p><div class="data-line"><span>Brand / product</span><span>Manufacturer · listed price</span></div>${r.alternatives.map(a=>`<div class="data-line"><strong>${safe(a.name)}</strong><span>${safe(a.manufacturer||"Not listed")} · pack ${safe(a.pack_size||"not listed")} · MRP <strong>${a.price!==null&&a.price!==undefined?money(a.price):"Price unavailable"}</strong>${r.isPmbi&&a.per_unit_price!==null&&a.per_unit_price!==undefined?" · per unit "+money(a.per_unit_price)+(a.saving_per_unit!==null&&a.saving_per_unit!==undefined?" · difference "+money(a.saving_per_unit):""):""}</span></div>`).join("")}<span class="tag">${r.isCandidate?"JAN AUSHADHI PRICE LEAD · REVIEW REQUIRED":(r.isPmbi?"POTENTIAL NPPA MATCHES":(r.dataStatus==="VERIFIED_SOURCE"?"OFFICIAL SOURCE RECORDS":"DEMO DATA ONLY"))}</span></div>`:""}
      <div class="result-warning"><span>ⓘ</span><p><strong>${safe(verdict)}:</strong> ${safe(r.reason)} ${r.isDemo?"This is a demonstration result, not verified live data.":""} Do not change your medicine based on this screen alone.</p></div>
      <div class="result-foot">${safe(sourceLine)}${r.confidence!==null?" · Match confidence: "+safe(r.confidence):""}</div></div></div>`;
    $("#save-result").addEventListener("click",()=>saveResult(r,saving));
  }
  function saveResult(r,saving) {
    const list=getStore();
    const item={id:Date.now(),name:r.name,composition:r.composition,price:r.brandPrice,altPrice:r.genericPrice,notes:r.isDemo?"Demo result — verify details before use.":("Safety status: "+verdictMeta(r.verdict)[0]),savedAt:new Date().toISOString()};
    list.unshift(item);setStore(list);medicines=list;updateCount();renderSavings();toast("Saved to My medicines on this device.");$("#save-result").textContent="✓ Saved";$("#save-result").disabled=true;
  }
  const trackedSaving = m => {const a=Number(m.price),b=Number(m.altPrice);return Number.isFinite(a)&&Number.isFinite(b)&&a>b?a-b:0;};
  function renderSavings(){const total=getStore().reduce((s,m)=>s+trackedSaving(m),0);$("#home-savings").textContent=money(total);}
  function updateCount(){const n=getStore().length;$("#medicine-count").textContent=n;$("#list-count-title").textContent=n+" saved medicine"+(n===1?"":"s");$("#list-subtitle").textContent=n+" item"+(n===1?"":"s");}
  function renderMedicines(){
    medicines=getStore();updateCount();renderSavings();const list=$("#my-medicines-list"),empty=$("#list-empty");
    empty.hidden=medicines.length>0;list.innerHTML="";
    medicines.forEach(m=>{
      const saving=trackedSaving(m),row=document.createElement("article");row.className="medicine-row";
      row.innerHTML=`<div class="medicine-symbol">▤</div><div class="medicine-main"><strong>${safe(m.name)}</strong><small>${safe(m.composition||"Composition not entered")}${m.notes?" · "+safe(m.notes):""}</small></div><div class="medicine-prices"><strong>${m.price!==null&&m.price!==""?money(m.price):"—"}</strong><small>${saving>0?"Potential difference "+money(saving):"Prices not compared"}</small></div><div class="row-actions"><button class="small-action" data-edit="${m.id}">Edit</button><button class="small-action" data-delete="${m.id}" aria-label="Delete ${safe(m.name)}">Delete</button></div>`;
      list.appendChild(row);
    });
    $$("[data-edit]",list).forEach(b=>b.addEventListener("click",()=>openEditor(Number(b.dataset.edit))));
    $$("[data-delete]",list).forEach(b=>b.addEventListener("click",()=>{const id=Number(b.dataset.delete);setStore(getStore().filter(m=>m.id!==id));renderMedicines();toast("Medicine removed from this device.");}));
  }
  const dialog=$("#medicine-dialog");
  function openEditor(id=null){
    editingId=id;const m=id?getStore().find(x=>x.id===id):null;
    $("#dialog-title").textContent=m?"Edit medicine":"Add a medicine";
    $("#edit-name").value=m?.name||"";$("#edit-composition").value=m?.composition||"";$("#edit-current-price").value=m?.price??"";$("#edit-alt-price").value=m?.altPrice??"";$("#edit-notes").value=m?.notes||"";
    dialog.showModal();
  }
  $("#add-manual-medicine").addEventListener("click",()=>openEditor());
  $("#empty-add").addEventListener("click",()=>openEditor());
  $("#cancel-editor").addEventListener("click",()=>dialog.close());
  $("#medicine-editor").addEventListener("submit",e=>{
    e.preventDefault();const old=getStore();const item={id:editingId||Date.now(),name:$("#edit-name").value.trim(),composition:$("#edit-composition").value.trim(),price:$("#edit-current-price").value===""?null:Number($("#edit-current-price").value),altPrice:$("#edit-alt-price").value===""?null:Number($("#edit-alt-price").value),notes:$("#edit-notes").value.trim(),savedAt:new Date().toISOString()};
    if(editingId){const i=old.findIndex(m=>m.id===editingId);if(i>=0)old[i]=item;else old.unshift(item);}else old.unshift(item);
    setStore(old);dialog.close();renderMedicines();toast(editingId?"Medicine updated.":"Medicine saved on this device.");
  });
  $("#export-list").addEventListener("click",()=>{
    const data=getStore();if(!data.length){toast("Your list is empty.");return;}
    const blob=new Blob([JSON.stringify(data,null,2)],{type:"application/json"}),url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download="medsetu-my-medicines.json";a.click();URL.revokeObjectURL(url);toast("Export started.");
  });
  const fileInput=$("#prescription-file");
  fileInput.addEventListener("change",async()=>{
    const file=fileInput.files?.[0];if(!file)return;
    if(file.size>10*1024*1024){toast("Please choose an image smaller than 10 MB.");fileInput.value="";return;}
    const preview=$("#file-preview");preview.hidden=false;$("#clear-file").hidden=false;
    const url=URL.createObjectURL(file);preview.innerHTML=`<img src="${url}" alt="Selected prescription preview"><span><strong>${safe(file.name)}</strong><br>Selected photo · review extracted text carefully</span>`;
    try {
      const form=new FormData();form.append("file",file);form.append("image",file);
      const res=await fetchCandidates(API.ocr,{method:"POST",body:form});
      const text=res.data?.text||res.data?.extracted_text||res.data?.ocr_text||res.data?.result?.text||"";
      if(text){const q=$("#medicine-query-secondary");q.value=text.slice(0,500);toast("Text extracted. Review it carefully, then search.");}
      else toast("Photo uploaded to the connected OCR endpoint. Review any extracted text before using it.");
    } catch {toast("OCR endpoint is not connected yet. You can still type the medicine name manually.");}
  });
  $("#clear-file").addEventListener("click",()=>{fileInput.value="";$("#file-preview").hidden=true;$("#file-preview").innerHTML="";$("#clear-file").hidden=true;});
  function setMapStatus(message){ $("#map-status").textContent=message; }
  function searchGoogleMaps(query){
    const cleanQuery=query.trim();
    if(!cleanQuery) return;
    const searchTerm="Jan Aushadhi Kendra "+cleanQuery;
    const encoded=encodeURIComponent(searchTerm);
    const iframe=$("#kendra-map");
    iframe.src="https://www.google.com/maps?q="+encoded+"&output=embed";
    const mapsUrl="https://www.google.com/maps/search/?api=1&query="+encoded;
    const directionsUrl="https://www.google.com/maps/dir/?api=1&destination="+encoded;
    $("#kendra-results").innerHTML=
      '<article class="kendra-result"><div class="action-icon teal">⌖</div><div><strong>Google Maps results for '+safe(searchTerm)+'</strong><p>Explore nearby search results, check addresses and choose a route. Google Maps listings are not proof of PMBI authorisation.</p><span class="map-unverified">Confirm Kendra authorisation before visiting</span><br><a href="'+safe(mapsUrl)+'" target="_blank" rel="noopener noreferrer">Open search in Google Maps ↗</a> &nbsp; · &nbsp; <a href="'+safe(directionsUrl)+'" target="_blank" rel="noopener noreferrer">Get directions ↗</a></div></article>';
    setMapStatus("Showing Google Maps search results for: "+cleanQuery+". Confirm the store in the official PMBI locator before travelling.");
  }
  $("#kendra-form").addEventListener("submit",e=>{
    e.preventDefault();
    searchGoogleMaps($("#kendra-location").value);
  });
  // Initial state
  updateCount();renderSavings();
})();