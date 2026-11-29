
let themePreference=null;try{themePreference=localStorage.getItem('towr-ui-theme');}catch(_){}
function setTheme(theme,persist=false){
 document.documentElement.dataset.theme=theme;
 const button=byId('theme-toggle'),dark=theme==='dark';button.setAttribute('aria-pressed',String(dark));button.title=dark?'Включить светлую тему':'Включить тёмную тему';
 button.querySelector('path').setAttribute('d',dark?'M12 8a4 4 0 1 0 0 8 4 4 0 1 0 0-8M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5':'M20 14a8 8 0 0 1-10-10A8 8 0 1 0 20 14');
 if(persist){themePreference=theme;try{localStorage.setItem('towr-ui-theme',theme);}catch(_){}}
}
byId('theme-toggle').onclick=()=>setTheme(document.documentElement.dataset.theme==='dark'?'light':'dark',true);
setTheme(document.documentElement.dataset.theme);
matchMedia('(prefers-color-scheme: dark)').addEventListener('change',event=>{if(themePreference!=='light'&&themePreference!=='dark')setTheme(event.matches?'dark':'light');});
