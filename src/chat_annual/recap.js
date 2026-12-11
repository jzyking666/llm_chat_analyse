(() => {
  const slides = [...document.querySelectorAll('.slide')];
  const next = document.querySelector('#next');
  const prev = document.querySelector('#prev');
  const chapters = document.querySelector('#chapters');
  let current = 0;
  function show(index, focus = true) {
    document.body.dataset.direction = index < current ? "back" : "forward";
    current = Math.max(0, Math.min(index, slides.length - 1));
    slides.forEach((slide, i) => { slide.hidden = i !== current; });
    const active = slides[current];
    active.scrollTop = 0;
    const progress = document.querySelector('#playhead');
    progress.max = slides.length;
    progress.value = current + 1;
    if (focus) active.querySelector('[tabindex]').focus({preventScroll: true});
    chapters.value = String(current + 1);
    document.querySelector('#position').textContent = (current + 1) + ' / ' + slides.length;
    prev.disabled = !current;
    next.textContent = !current ? '翻开年鉴 →' : current === slides.length - 1 ? '再看一次 ↺' : '下一页 →';
    // Keep the browser Back button available for returning to the workspace.
    if (location.hash !== '#' + active.id) {
      try { history.replaceState(null, '', '#' + active.id); } catch { /* Offline file viewers may disallow history changes. */ }
    }
  }
  function fromHash(focus) {
    const match = /^#p(\d+)$/.exec(location.hash);
    show(match ? Number(match[1]) - 1 : 0, focus);
  }
  prev.onclick = () => show(current - 1);
  next.onclick = () => show(current === slides.length - 1 ? 0 : current + 1);
  chapters.onchange = () => show(Number(chapters.value) - 1);
  window.addEventListener('hashchange', () => fromHash(true));
  window.addEventListener('keydown', event => {
    if (event.altKey || event.metaKey || event.ctrlKey || event.shiftKey ||
        event.target.closest('select,input,textarea,[contenteditable="true"]')) return;
    const pages = {ArrowRight:current+1, ArrowLeft:current-1, Home:0, End:slides.length-1};
    if (Object.hasOwn(pages, event.key)) { event.preventDefault(); show(pages[event.key]); }
  });
  let start;
  const main = document.querySelector('main');
  main.addEventListener('touchstart', event => {
    start = event.touches.length === 1 ? event.touches[0] : null;
  }, {passive:true});
  main.addEventListener('touchcancel', () => { start = null; });
  main.addEventListener('touchend', event => {
    if (!start) return;
    const dx = event.changedTouches[0].clientX - start.clientX;
    const dy = event.changedTouches[0].clientY - start.clientY;
    if (Math.abs(dx) > 60 && Math.abs(dx) > 2 * Math.abs(dy)) show(current + (dx < 0 ? 1 : -1));
    start = null;
  }, {passive:true});
  document.body.classList.add('playing');
  document.querySelector('#player').hidden = false;
  const bars = [...document.querySelectorAll('.month-bar')];
  if (bars.length) {
    const value = document.querySelector('#month-value');
    const selectMonth = bar => {
      bars.forEach(item => item.setAttribute('aria-pressed', String(item === bar)));
      value.textContent = bar.dataset.month + '　' + bar.dataset.count + ' 条';
    };
    bars.forEach(bar => bar.addEventListener('click', () => selectMonth(bar)));
    selectMonth(bars.reduce((peak, bar) => +bar.dataset.count > +peak.dataset.count ? bar : peak));
  }
  const print = document.querySelector('#print');
  print.hidden = false;
  const cardPrint = document.querySelector('.card-print');
  cardPrint.hidden = false;
  cardPrint.onclick = () => {
    document.body.classList.add('card-only');
    window.print();
  };
  const wholeBook = () => document.body.classList.remove('card-only');
  window.addEventListener('afterprint', wholeBook);
  print.onclick = () => { wholeBook(); window.print(); };
  fromHash(false);
})();
