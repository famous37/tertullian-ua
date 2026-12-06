'use strict';
const fallback='tertullian-v1.0.6';
const api='https://api.github.com/repos/famous37/tertullian-android/releases/latest';
const root=document.getElementById('reader-loading'),message=document.getElementById('reader-message'),retry=document.getElementById('reader-retry');
const validTag=tag=>typeof tag==='string'&&/^tertullian-v\d{1,5}\.\d{1,5}\.\d{1,5}$/.test(tag);
const base=tag=>'https://cdn.jsdelivr.net/gh/famous37/tertullian-android@'+tag+'/app/src/main/assets/';
async function request(url,ms=15000){const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),ms);try{const response=await fetch(url,{signal:controller.signal,credentials:'omit'});if(!response.ok)throw Error('Unavailable');return response}finally{clearTimeout(timer)}}
async function latest(){try{const response=await request(api,6000),release=await response.json();if(!release.draft&&!release.prerelease&&validTag(release.tag_name))return release.tag_name}catch(_){}return fallback}
function stylesheet(url){return new Promise((resolve,reject)=>{const e=document.createElement('link');e.rel='stylesheet';e.href=url;e.onload=resolve;e.onerror=()=>reject(Error('Styles unavailable'));document.head.append(e)})}
function script(url){return new Promise((resolve,reject)=>{const e=document.createElement('script');e.src=url;e.async=false;e.onload=resolve;e.onerror=()=>reject(Error('Library unavailable'));document.body.append(e)})}
async function start(){try{let tag=await latest(),url=base(tag),markup;try{markup=await (await request(url+'index.html')).text()}catch(error){if(tag===fallback)throw error;tag=fallback;url=base(tag);markup=await (await request(url+'index.html')).text()}
const doc=new DOMParser().parseFromString(markup,'text/html');
if(!doc.querySelector('#main')||!doc.querySelector('#language'))throw Error('Reader unavailable');
const favicon=document.createElement('link');favicon.rel='icon';favicon.href=url+'tertullian-icon.png';document.head.append(favicon);
const expected=['data.js','data-en.js','reader-format.js','app.js'];
const actual=[...doc.body.querySelectorAll('script')].map(s=>s.getAttribute('src'));
if(expected.some((name,i)=>actual[i]!==name)||actual.length!==expected.length)throw Error('Reader layout unavailable');
doc.querySelectorAll('script,link,iframe,object,embed').forEach(e=>e.remove());
await stylesheet(url+'style.css');
for(const node of [...doc.body.children])document.body.append(document.importNode(node,true));
for(const name of expected)await script(url+name);
if(!Array.isArray(window.BOOKS)||!Array.isArray(window.BOOKS_EN)||!document.querySelector('#main h1'))throw Error('Reader initialization unavailable');
root.remove();
}catch(_){message.textContent='Не вдалося завантажити бібліотеку. Перевірте підключення до інтернету.';retry.hidden=false}}
retry.addEventListener('click',()=>location.reload());start();
