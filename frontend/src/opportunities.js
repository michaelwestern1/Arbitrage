/* Modern React presentation island. Same public interface as V68. */
import React from "react";
import {createRoot} from "react-dom/client";
import {flushSync} from "react-dom";
import bookIcons from "./book-icons.json";
import utilityCSS from "./utilities.css?inline";
const utilityStyle=document.createElement("style");
utilityStyle.textContent=utilityCSS;
document.head.append(utilityStyle);
(function () {
  'use strict';
  const h = React.createElement;
  const mounts = new Map();

  // Build-time site icons with neutral text fallbacks; no browser requests to third parties.
  const bookMarks={bet365:['365','green'],bet99:['99','green'],betmgm:['MGM','gold'],fanduel:['FD','blue'],draftkings:['DK','green'],pinnacle:['PIN','blue'],caesars:['CZ','gold'],'888sport':['888','slate'],hardrockbet:['HR','purple'],betano:['BA','red'],betrivers:['BR','blue'],betway:['BW','slate'],bwin:['BW','gold'],northstarbets:['NS','blue'],daznbet:['DAZN','slate'],betnova:['BN','red'],neobet:['NEO','purple'],thescorebet:['S','blue'],pointsbet:['PB','red'],sportsinteraction:['SI','blue'],ballybet:['BB','red'],powerplay:['PP','purple'],partysports:['PS','gold'],playfallsview:['PF','gold'],proline:['PL','green'],prolineplus:['PL','green'],tonybet:['TB','green'],betvictor:['BV','blue']};
  function bookInfo(value) {
    const name=String(value??'Unknown book').replace(/\s*\(CA\s*-\s*ON\)\s*$/i, '');
    const rawKey=name.replace(/(?:\s+(?:Ontario|CA))+$/i,'').toLowerCase().replace(/[^a-z0-9]/g,'');
    const key=({prolineplus:'proline',ballybetuscanada:'ballybet',ballybetusandcanada:'ballybet'})[rawKey]||rawKey;
    const [mark,tone]=bookMarks[key]||[name.replace(/[^a-z0-9]/gi,'').slice(0,3).toUpperCase()||'—','slate'];
    const src=Object.hasOwn(bookIcons,key) && typeof bookIcons[key]==='string' && bookIcons[key].startsWith('data:image/png;base64,') ? bookIcons[key] : null;
    return {name,mark,tone,src};
  }
  class BookLabel extends React.Component {
    state={failed:null};
    render(){const {leg,iconOnly=false}=this.props;
    const {name,mark,tone,src}=bookInfo(leg.book);
    const failed=this.state.failed;
    return h('span',{className:iconOnly?'book-chip book-icon-only':'book-chip'},src && failed!==src ? h('img',{
      src,alt:'','aria-hidden':'true',width:28,height:28,decoding:'async',className:'book-icon',onError:()=>this.setState({failed:src})
    }) : h('span',{className:'book-mark','data-tone':tone,'aria-hidden':'true'},mark),!iconOnly&&h('span',null,name));
  }}
  // The remaining legacy views share the same local icon map without creating
  // hundreds of React roots for raw price tables.
  window.ArbBookIcons={make(value,iconOnly=false){
    const {name,mark,tone,src}=bookInfo(value),wrap=document.createElement('span');
    wrap.className=iconOnly?'book-chip book-icon-only':'book-chip';
    const fallback=document.createElement('span');fallback.className='book-mark';fallback.dataset.tone=tone;fallback.setAttribute('aria-hidden','true');fallback.textContent=mark;
    if(src){const img=document.createElement('img');img.className='book-icon';img.alt='';img.setAttribute('aria-hidden','true');img.width=28;img.height=28;img.decoding='async';img.addEventListener('error',()=>img.replaceWith(fallback),{once:true});img.src=src;wrap.append(img)}else wrap.append(fallback);
    if(!iconOnly){const text=document.createElement('span');text.textContent=name;wrap.append(text)}return wrap;
  }};
  // The controller owns saved selections and scan safeguards. React owns the
  // complete searchable filter surface, including local display preferences.
  let pickerMount=null;
  class FilterPicker extends React.Component {
    constructor(props){super(props);this.state={query:props.initialSearch||'',details:false,revision:0}}
    render(){const {kind,options,checked,onToggle,onAll,onNone,onSearch}=this.props;
    const {query,details}=this.state;
    const visible=options.filter(x=>(x.title+' '+x.sub+' '+(x.detail||'')).toLowerCase().includes(query.trim().toLowerCase()));
    const update=fn=>{fn();this.setState(x=>({revision:x.revision+1}))};
    return h('div',{className:'filter-react'},
      h('input',{type:'search',className:'picker-search','aria-label':'Search '+kind,placeholder:'Search '+kind,value:query,onChange:e=>{this.setState({query:e.target.value});onSearch(e.target.value)}}),
      h('div',{className:'picker-actions'},h('button',{type:'button',onClick:()=>update(onAll)},kind==='markets'?'Standard only':'All'),h('button',{type:'button',onClick:()=>update(onNone)},'None'),h('small',{className:'muted',role:'status'},options.filter(x=>checked(x.key)).length+' selected'),kind==='sportsbooks'&&h('label',{className:'details-toggle'},h('input',{type:'checkbox',checked:details,onChange:e=>this.setState({details:e.target.checked})}),'Feed details')),
      h('div',{className:'list filter-list '+(kind==='sportsbooks'?'book-list':'')},visible.length?visible.map(x=>h('label',{className:'choice filter-choice',key:x.key},
        kind==='sportsbooks'?h(BookLabel,{leg:{book:x.title},iconOnly:true}):null,
        h('div',{className:'grow min-w-0'},h('span',{className:'choice-name'},x.title),x.sub&&h('span',{className:'subtext feed-status','data-state':x.state||'neutral'},x.sub),details&&x.detail&&h('span',{className:'subtext feed-detail'},x.detail)),
        h('input',{type:'checkbox','aria-label':x.title,checked:checked(x.key),onChange:e=>{const value=e.target.checked;update(()=>onToggle(x.key,value))}}))):h('p',{className:'muted picker-empty'},'No matches. Try another search.')));
  }}
  window.ArbFilterPicker={
    render(node,props){if(pickerMount?.node!==node){this.clear();pickerMount={node,root:createRoot(node)}}flushSync(()=>pickerMount.root.render(h(FilterPicker,props)))},
    clear(){if(pickerMount){pickerMount.root.unmount();pickerMount=null}}
  };
  window.ArbFrontendVersion='71';

  function PriceSide({ leg, conditional, api }) {
    return h('div', {className:'odds-side'},
      h('span', null, api.label(leg)),
      h('span', {className:'odds-value'}, api.odds(leg.odds)),
      h(BookLabel, {leg}),
      conditional && h('span', {className:'source-note'},
        (api.providerNames[leg.provider] || leg.provider || 'Unknown source') + ' · ' + (leg.region || 'Region unverified')));
  }

  function OpportunityRow({ item, conditional, api }) {
    return h('tr', {'data-react-row':'1','data-expires':String(api.displayExpiry(item)),
        'data-result-scope':conditional?'research':'ontario'},
      h('td', null,
        h('span',{className:'result-roi'+(conditional?'':' verified')},'+'+item.roi_pct.toFixed(2)+'%'),
        h('button',{className:'row-calculator',type:'button',onClick:()=>api.openCalc(item,conditional)},'Calculator')),
      h('td',null,h('div',{className:'event-title'},item.event_name),
        h('div',{className:'event-meta'},api.sportName(item.sport)+' · '+api.date(item.commence))),
      h('td',null,h('div',{className:'market-name'},api.marketName(item)),
        item.subject && h('div',{className:'market-context'},item.subject),
        item.roster_reference && h('div',{className:'market-context'},'Roster reference matched '+item.roster_reference.observed_on)),
      h('td',null,h('div',{className:'odds-pair'},item.legs.map((leg,i)=>h(PriceSide,{key:i,leg,conditional,api})))));
  }

  function OpportunityTable({ items, conditional, api }) {
    if (!items.length) return h('div',{className:'empty'},'No fresh results remain in this snapshot.');
    return h('div',{className:'tablewrap'},h('table',{className:'resulttable opportunity-table','aria-label':conditional?'Conditional Canadian research results':'Ontario-labelled results'},
      h('thead',null,h('tr',null,['ROI (theoretical)','Event / date','Market','Outcomes / prices / books'].map(x=>h('th',{key:x,scope:'col'},x)))),
      h('tbody',null,items.map((item,i)=>h(OpportunityRow,{key:i,item,conditional,api})))));
  }

  function render(state) {
    flushSync(() => state.root.render(h(OpportunityTable,{items:state.items,conditional:state.conditional,api:state.api})));
  }

  window.ArbResults = {
    mount(items,conditional,api) {
      const node=document.createElement('div');
      node.dataset.reactResults='1';
      const state={node,root:createRoot(node),items:items.filter(api.displayCurrent),conditional,api};
      mounts.set(node,state);
      render(state);
      return node;
    },
    expire() {
      let changed=false;
      for(const [node,state] of mounts) {
        if(!node.isConnected) {state.root.unmount();mounts.delete(node);continue;}
        const fresh=state.items.filter(state.api.displayCurrent);
        if(fresh.length!==state.items.length){state.items=fresh;render(state);changed=true;}
      }
      return changed;
    },
    unmountAll() {
      for(const state of mounts.values())state.root.unmount();
      mounts.clear();
    }
  };
})();
