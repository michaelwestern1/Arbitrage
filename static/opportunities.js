/* React presentation island for the existing ArbCanada JavaScript controller.
 * Pure display components: no provider requests, no calculation changes. */
(function () {
  'use strict';
  if (!window.React || !window.ReactDOM) return;
  const h = React.createElement;
  const mounts = new Map();

  // Local, text-based brand identifiers: no third-party logos, network calls or implied endorsements.
  const bookMarks={bet365:['365','green'],bet99:['99','green'],betmgm:['MGM','gold'],fanduel:['FD','blue'],draftkings:['DK','green'],pinnacle:['PIN','blue'],caesars:['CZ','gold'],'888sport':['888','slate'],hardrockbet:['HR','purple'],betano:['BA','red'],betrivers:['BR','blue'],betway:['BW','slate'],bwin:['BW','gold'],northstarbets:['NS','blue'],daznbet:['DAZN','slate'],betnova:['BN','red'],neobet:['NEO','purple'],thescorebet:['S','blue'],pointsbet:['PB','red'],sportsinteraction:['SI','blue'],ballybet:['BB','red'],powerplay:['PP','purple'],partysports:['PS','gold'],playfallsview:['PF','gold'],proline:['PL','green'],prolineplus:['PL','green'],tonybet:['TB','green'],betvictor:['BV','blue']};
  function BookLabel({ leg }) {
    const name=String(leg.book).replace(' (CA - ON)', '');
    const key=name.replace(/(?:\s+(?:Ontario|CA))+$/i,'').toLowerCase().replace(/[^a-z0-9]/g,'');
    const [mark,tone]=bookMarks[key]||[name.replace(/[^a-z0-9]/gi,'').slice(0,3).toUpperCase()||'—','slate'];
    return h('span',{className:'book-chip'},h('span',{className:'book-mark','data-tone':tone,'aria-hidden':'true'},mark),h('span',null,name));
  }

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
    ReactDOM.render(h(OpportunityTable,{items:state.items,conditional:state.conditional,api:state.api}),state.node);
  }

  window.ArbResults = {
    mount(items,conditional,api) {
      const node=document.createElement('div');
      node.dataset.reactResults='1';
      const state={node,items:items.filter(api.displayCurrent),conditional,api};
      mounts.set(node,state);
      render(state);
      return node;
    },
    expire() {
      let changed=false;
      for(const [node,state] of mounts) {
        if(!node.isConnected) {ReactDOM.unmountComponentAtNode(node);mounts.delete(node);continue;}
        const fresh=state.items.filter(state.api.displayCurrent);
        if(fresh.length!==state.items.length){state.items=fresh;render(state);changed=true;}
      }
      return changed;
    },
    unmountAll() {
      for(const node of mounts.keys())ReactDOM.unmountComponentAtNode(node);
      mounts.clear();
    }
  };
})();
