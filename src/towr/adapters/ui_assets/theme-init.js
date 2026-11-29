
(()=>{let theme;try{theme=localStorage.getItem('towr-ui-theme');}catch(_){}
document.documentElement.dataset.theme=theme==='light'||theme==='dark'?theme:matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';})();
