/* Installed before article navigation so the first anchor is already visible. */
(() => {
  const root = document.documentElement;
  const toolbar = document.querySelector('.view-switch');
  const top = document.querySelector('.top');
  const sections = [...document.querySelectorAll('main.deck > section')];
  const blocks = [...document.querySelectorAll('main.deck > section > [data-view]')]
    .filter(block => block.dataset.view !== 'shared');
  const buttons = [...toolbar.querySelectorAll('button')];

  function locate(hash) {
    let id;
    try { id = decodeURIComponent(hash.slice(1)); } catch { return null; }
    return /^\d+$/.test(id) ? sections[Number(id) - 1] : document.getElementById(id);
  }

  function preferred(url) {
    return url.searchParams.get('view') === 'dense' ? 'dense' : 'precision';
  }

  function reveal(view) {
    root.dataset.activeView = view;
    for (const block of blocks) block.hidden = block.dataset.view !== view;
    for (const button of buttons) {
      button.setAttribute('aria-pressed', String(button.value === view));
    }
  }

  function measure() {
    root.style.setProperty('--view-header-height', top.offsetHeight + 'px');
    root.style.setProperty('--view-offset', (top.offsetHeight + toolbar.offsetHeight + 12) + 'px');
  }

  function privateView(target) {
    const value = target?.closest('[data-view]')?.dataset.view;
    return value === 'precision' || value === 'dense' ? value : null;
  }

  function syncAnchor(url, target) {
    const view = privateView(target);
    if (view) url.searchParams.set('view', view);
    reveal(view || preferred(url));
  }

  function push(url) {
    const section = window.lessonNav?.refresh();
    if (section) history.replaceState({...history.state, dualSection: section.id}, '');
    history.pushState(null, '', url);
  }

  function navigate(target, {write = false, focus = false} = {}) {
    const url = new URL(location.href);
    if (write && target) {
      url.hash = target.id;
      url.searchParams.set('view', root.dataset.activeView);
    }
    syncAnchor(url, target);
    if (url.href !== location.href) {
      if (write) push(url);
      else history.replaceState(history.state, '', url);
    }
    if (target) {
      root.classList.remove('toc-open');
      top.querySelector('.toc-toggle')?.setAttribute('aria-expanded', 'false');
      target.scrollIntoView({block: 'start', behavior: 'instant'});
      if (focus) {
        const destination = sections.includes(target) ? target.querySelector('h1,h2') || target : target;
        if (!destination.matches('a[href], button, [tabindex]')) destination.tabIndex = -1;
        destination.focus({preventScroll: true});
      }
    }
    window.lessonNav?.refresh();
    dispatchEvent(new Event('lesson:navigate'));
  }

  let pendingHistory;
  function restoreHistory() {
    cancelAnimationFrame(pendingHistory);
    pendingHistory = requestAnimationFrame(() => {
      const target = locate(location.hash) || document.getElementById(history.state?.dualSection || 'intro');
      navigate(target, {focus: !!privateView(target)});
    });
  }

  history.scrollRestoration = 'manual';
  syncAnchor(new URL(location.href), locate(location.hash));
  toolbar.hidden = false;
  measure();
  const observer = new ResizeObserver(measure);
  observer.observe(top);
  observer.observe(toolbar);

  toolbar.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button || button.value === root.dataset.activeView) return;
    const current = window.lessonNav.refresh();
    const url = new URL(location.href);
    url.searchParams.set('view', button.value);
    url.hash = current.id;
    push(url);
    navigate(current);
  });

  document.addEventListener('click', event => {
    if (event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
    const anchor = event.target.closest('a[href^="#"]');
    if (!anchor || anchor.target || anchor.hasAttribute('download')) return;
    const target = locate(anchor.hash);
    if (!target) return;
    event.preventDefault();
    navigate(target, {write: true, focus: true});
  });
  addEventListener('popstate', restoreHistory);
  addEventListener('hashchange', restoreHistory);
  window.lessonViews = {
    locate,
    navigate,
    line: () => toolbar.getBoundingClientRect().bottom + 16,
    isPrivate: target => !!privateView(target),
  };
})();
