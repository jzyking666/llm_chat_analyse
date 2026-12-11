// Runs only on the selected service. Discovery returns titles and links; text is read on selection.
({site, action, expected, marker, entry, automatic}) => {
  if (!site.hosts.includes(location.hostname) || location.protocol !== 'https:' || location.port) return {error:'origin'};
  if (/^(verification|just a moment[.…]*|(?:安全|访问|滑动|人机)验证(?:页面)?)$/i.test(document.title.trim())) return {error:'verification'};
  const path = new RegExp(site.path, 'i');
  const clean = raw => {
    let url;
    try { url = new URL(raw, location.href); } catch { return null; }
    if (url.protocol !== 'https:' || url.port || url.username || url.password || !site.hosts.includes(url.hostname)) return null;
    if (url.host !== location.host && url.host.replace(/^www\./,'') !== location.host.replace(/^www\./,'')) return null;
    // Queries and SPA fragments may identify another conversation. Ambiguous
    // views are pinned in place instead of reopening a stripped URL.
    if (site.query_route && new RegExp('^' + site.query_route[0] + '$').test(url.pathname) && !url.hash) {
      const params = [...url.searchParams];
      if (params.length === 1 && site.query_route[1].includes(params[0][0]) && /^[a-z0-9_-]{1,128}$/i.test(params[0][1])) return url.href;
    }
    if (!path.test(url.pathname) || url.search || url.hash || /\/(new|login|signin|settings|search|history|new-chat)\/?$/i.test(url.pathname)) return null;
    return url.href;
  };
  const sameThread = (left, right) => {
    const a=clean(left), b=clean(right);
    if (!a || !b) return false;
    const normalized = value => value.replace(/^https:\/\/www\./,'https://').replace(/\/$/,'');
    return normalized(a)===normalized(b);
  };
  const visible = node => node.getClientRects().length > 0;
  const user = site.user + ',[data-message-author-role="user"],[data-message-role="user"],[data-role="user"],[data-testid="user-message"]';
  const assistant = site.assistant + ',[data-message-author-role="assistant"],[data-message-role="assistant"],[data-role="assistant"],[data-testid="assistant-message"]';
  const selector = user + ',' + assistant;
  const chatNodes = () => [...document.querySelectorAll(selector)].filter(node => visible(node) && !node.closest('nav,aside,[role=navigation],form'));
  const binding = '__chatAnnualCurrentView';
  const sidebar = 'nav,aside,[role=navigation],[class*="side-bar" i],[class*="conversation-list" i],[class*="session-list" i],[class*="sidebar" i],[class*="history" i],[data-testid*="history" i],[data-testid*="sidebar" i]';
  const rowSelector = '[data-session-id],[data-conversation-id],[data-chat-id],[data-testid="history-item"],[class*="session-item" i],[class*="sessionItem"],[class*="history-item" i],[class*="historyItem"],[class*="conversation-item" i]';
  const titleOf = el => {
    const titleNode=el.querySelector('[data-testid="conversation-title"],[class*="item__title"],[class*="item-title"],[class*="itemTitle"]');
    let value=el.title || titleNode?.innerText || el.getAttribute('aria-label');
    if (!value) {
      const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);
      const parts=[];
      while(walker.nextNode()) {
        const node=walker.currentNode, parent=node.parentElement, text=node.textContent.trim();
        if(!text || !visible(parent) || parent.closest('[hidden],[aria-hidden="true"],svg,[role=menu]')) continue;
        const control=parent.closest('button,[role=button]');
        if(control && control!==el && el.contains(control)) continue;
        parts.push(text);
      }
      value=parts.length>1 && parts.every(s=>s===parts[0]) ? parts[0] : parts.join(' ');
    }
    return (value || '').trim().slice(0,200);
  };
  const utilityTitle = /^(查找|搜索|新建|创建|发起|开始)(对话|会话|聊天|项目)$|^(search|find|new|start) (chats?|conversations?|projects?)$/i;
  const entries = () => [...document.querySelectorAll(rowSelector)].filter(node => {
    if (!visible(node) || !node.closest(sidebar) || node.closest('a,form,[role=menu],main article') || node.querySelector('a[href]')) return false;
    // CSS modules use the same prefix for a row's title and its menu/actions.
    if (node.matches('[aria-haspopup],[role=menuitem],a,[class*="delete" i],[class*="action" i],[class*="rename" i],[class*="menu" i]')) return false;
    return !node.parentElement?.closest(rowSelector) && !node.closest(selector);
  });
  const active = node => node?.matches('[aria-current=true],[aria-current=page],[aria-selected=true],[data-active=true],[data-state=active],[data-selected=true],[class~="active"],[class*="_active_"],[class*="--active"]') || !!node?.querySelector('[class~="text-title-attachment"]');
  if (action === 'open_entry') {
    const matches=entries().filter(n=>titleOf(n)===entry);
    if(matches.length!==1) return {opened:false};
    const row=matches[0], old=chatNodes();
    window.__annualEntry?.observer?.disconnect();
    const state={entry,already:!!active(row),old,mutated:false,previous:location.href};
    state.observer=new MutationObserver(()=>{state.mutated=true;state.observer.disconnect()});
    for(const n of old)state.observer.observe(n,{characterData:true,childList:true,subtree:true});
    window.__annualEntry=state;
    row.click();
    return {opened:true};
  }
  if (action === 'list') {
    const rows = new Map();
    for (const a of document.querySelectorAll('a[href]')) {
      if (!a.closest(sidebar) && !a.closest('[data-testid*="conversation" i]')) {
        // Kimi also renders its history in an unlabelled layout column.
        if (site.provider!=='kimi' || a.closest('main,article,footer,form,[contenteditable=true]')) continue;
      }
      if (a.closest(selector)) continue;
      const url = clean(a.href);
      const title = titleOf(a);
      if (url && title && visible(a)) rows.set(url, {url,title});
    }
    const grouped = new Map();
    for(const node of entries()) {
      const title=titleOf(node);
      const id=node.dataset.sessionId || node.dataset.conversationId || node.dataset.chatId;
      const prefix={kimi:'/chat/',qwen:location.hostname==='chat.qwen.ai'?'/c/':'/chat/',claude:'/chat/',grok:'/c/'}[site.provider];
      if (title && prefix && id && /^[a-z0-9_-]{1,128}$/i.test(id)) {
        const url=clean(prefix+id);
        if(url && !rows.has(url))rows.set(url,{url,title});
      } else if(title && !utilityTitle.test(title)) grouped.set(title,(grouped.get(title)||0)+1);
    }
    for(const [title,count] of grouped) {
      if(count===1 && ![...rows.values()].some(r=>r.title===title))rows.set('entry:'+title,{entry:title,title});
    }
    const nodes = chatNodes();
    if (nodes.length) {
      const url = clean(location.href);
      if (url && ![...rows.values()].some(r=>r.url && sameThread(r.url,url))) rows.set(url,{url,title:document.title});
      if (!url && (!automatic || !rows.size) && new Set(nodes.map(n=>n.matches(user))).size===2) {
        const previous = window[binding];
        if (previous) previous.observer.disconnect();
        const observer = new MutationObserver(() => { observer.disconnect(); delete window[binding]; });
        for (const node of nodes) observer.observe(node,{childList:true,subtree:true,characterData:true});
        window[binding] = {marker,observer,first:nodes[0],last:nodes.at(-1),url:location.href,title:document.title};
        rows.set(marker,{live:marker,title:document.title || '当前会话'});
      }
    }
    if (!rows.size && automatic) {
      const labels=/^(open sidebar|expand sidebar|show sidebar|展开侧栏|展开侧边栏|打开侧边栏|显示侧边栏)$/i;
      const toggle=[...document.querySelectorAll('button[aria-label],button[title]')].find(n=>
        visible(n) && labels.test((n.getAttribute('aria-label') || n.title).trim()) && n.getAttribute('aria-expanded')!=='true');
      if(toggle && window.__annualOpenedSidebar!==toggle){window.__annualOpenedSidebar=toggle;toggle.click()}
    }
    return {rows:[...rows.values()]};
  }
  const nodes = chatNodes();
  if (entry) {
    const b=window.__annualEntry;
    if (!b || b.entry!==entry || !nodes.length) return {error:'changed'};
    const hits=entries().filter(n=>titleOf(n)===entry);
    const changed=nodes.length!==b.old.length || b.mutated || nodes.some((n,i)=>n!==b.old[i]);
    const routeChanged=location.href!==b.previous && !!clean(location.href);
    const matchesQuestion=nodes.find(n=>n.matches(user))?.innerText.trim()===entry;
    if (!(hits.length===1 && ((active(hits[0]) && (b.already || changed)) || (changed && matchesQuestion))) && !(routeChanged && changed)) return {error:'changed'};
  } else if (marker) {
    const b = window[binding];
    if (!b || b.marker !== marker || b.url !== location.href || b.title !== document.title ||
        b.first !== nodes[0] || b.last !== nodes.at(-1)) return {error:'changed'};
  } else if (!expected || !sameThread(location.href,expected)) return {error:'changed'};
  const turns = [];
  const roles = new Map();
  for (const node of nodes) {
    const u=node.matches(user), a=node.matches(assistant);
    if (u === a) return {error:'ambiguous'};
    roles.set(node,u?'user':'assistant');
  }
  for (const node of nodes) {
    let parent=node.parentElement, nested=false;
    while(parent) {
      if(roles.has(parent)) {
        if(roles.get(parent)!==roles.get(node)) return {error:'ambiguous'};
        nested=true; break;
      }
      parent=parent.parentElement;
    }
    if(nested) continue;
    const content=node.innerText.trim();
    if(content) turns.push({role:roles.get(node),content});
  }
  return {turns};
}
