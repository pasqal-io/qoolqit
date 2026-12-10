const __vite__mapDeps=(i,m=__vite__mapDeps,d=(m.f||(m.f=["_astro/mermaid.core.Do5x-Rha.js","_astro/chunk-Y2CYZVJY.DsF7k-Jl.js","_astro/chunk-DUW6YSOI.BXwCdHHB.js","_astro/chunk-M57EVK23.Cgg4sKix.js","_astro/chunk-LEVMRMFU.hixS-Nw-.js","_astro/chunk-AXFCVDMN.lxHLqpoJ.js","_astro/chunk-X4PVCEUW.9-oHQeG0.js","_astro/chunk-BG4553SI.BNM_WL5k.js","_astro/d3-selection.50GPHCQb.js","_astro/rolldown-runtime.pP25SEvz.js","_astro/preload-helper.BFQOG0ub.js","_astro/chunk-STOXU5M4.D1MlffRS.js","_astro/chunk-R3KSYZAL.jhOieCVj.js","_astro/chunk-6MUBBAK2.VbF0Go6W.js","_astro/dist.C8RVrun9.js","_astro/chunk-J5ZVWO5B.Ddht6hlJ.js","_astro/rough.esm.Dy-Kn_BL.js","_astro/chunk-DQASFODM.DBz2O_Yr.js"])))=>i.map(i=>d[i]);
import{t as e}from"./prefetch.fQP9D0Mh.js";import{t}from"./preload-helper.BFQOG0ub.js";var n=(...e)=>console.error(`[astro-mermaid]`,...e),r=()=>document.querySelectorAll(`pre.mermaid`).length>0,i=null;async function a(){return i||(i=t(async()=>{let{default:e}=await import(`./mermaid.core.Do5x-Rha.js`);return{default:e}},__vite__mapDeps([0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17])).then(async({default:e})=>{let t=[];if(t&&t.length>0){t.length;let n=t.map(e=>e.icons?{name:e.name,icons:e.icons}:{name:e.name,loader:()=>fetch(e.url).then(e=>e.json())});await e.registerIconPacks(n)}return e}).catch(e=>{throw n(`Failed to load mermaid:`,e),i=null,e}),i)}var o={startOnLoad:!1,theme:`default`},s={light:`default`,dark:`dark`};async function c(){let e=document.querySelectorAll(`pre.mermaid`);if(e.length,e.length===0)return;let t=await a(),r=o.theme;{let e=document.documentElement.getAttribute(`data-theme`),t=document.body.getAttribute(`data-theme`);r=s[e||t]||o.theme}t.initialize({...o,theme:r,gitGraph:{mainBranchName:`main`,showCommitLabel:!0,showBranches:!0,rotateCommitLabel:!0}});for(let r of e){if(r.hasAttribute(`data-processed`))continue;r.hasAttribute(`data-diagram`)||r.setAttribute(`data-diagram`,r.textContent||``);let e=r.getAttribute(`data-diagram`)||``,i=`mermaid-`+Math.random().toString(36).slice(2,11);try{let n=document.getElementById(i);n&&n.remove();let{svg:a}=await t.render(i,e);r.innerHTML=a,r.setAttribute(`data-processed`,`true`)}catch(e){n(`Mermaid rendering error for diagram:`,i,e);let t=document.createElement(`div`);t.style.cssText=`color: red; padding: 1rem; border: 1px solid red; border-radius: 0.5rem;`;let a=document.createElement(`strong`);a.textContent=`Error rendering diagram:`;let o=document.createElement(`span`);o.textContent=` `+(e.message||`Unknown error`),t.appendChild(a),t.appendChild(o),r.textContent=``,r.appendChild(t),r.setAttribute(`data-processed`,`true`)}}}r()&&c();{let e=new MutationObserver(e=>{for(let t of e)t.type===`attributes`&&t.attributeName===`data-theme`&&(document.querySelectorAll(`pre.mermaid[data-processed]`).forEach(e=>{e.removeAttribute(`data-processed`)}),c())});e.observe(document.documentElement,{attributes:!0,attributeFilter:[`data-theme`]}),e.observe(document.body,{attributes:!0,attributeFilter:[`data-theme`]})}document.addEventListener(`astro:after-swap`,()=>{r()&&c()});var l=document.createElement(`style`);l.textContent=`
            /* Prevent layout shifts by setting minimum height */
            pre.mermaid {
              display: flex;
              justify-content: center;
              align-items: center;
              margin: 2rem 0;
              padding: 1rem;
              background-color: transparent;
              border: none;
              overflow: auto;
              min-height: 200px; /* Prevent layout shift */
              position: relative;
            }
            
            /* Loading state with skeleton loader */
            pre.mermaid:not([data-processed]) {
              background: linear-gradient(90deg, #f0f0f0 25%, #e0e0e0 50%, #f0f0f0 75%);
              background-size: 200% 100%;
              animation: shimmer 1.5s infinite;
            }
            
            /* Dark mode skeleton loader */
            [data-theme="dark"] pre.mermaid:not([data-processed]) {
              background: linear-gradient(90deg, #2a2a2a 25%, #3a3a3a 50%, #2a2a2a 75%);
              background-size: 200% 100%;
            }
            
            @keyframes shimmer {
              0% {
                background-position: -200% 0;
              }
              100% {
                background-position: 200% 0;
              }
            }
            
            /* Show processed diagrams with smooth transition */
            pre.mermaid[data-processed] {
              animation: none;
              background: transparent;
              min-height: auto; /* Allow natural height after render */
            }
            
            /* Ensure responsive sizing for mermaid SVGs */
            pre.mermaid svg {
              max-width: 100%;
              height: auto;
            }
            
            /* Optional: Add subtle background for better visibility */
            @media (prefers-color-scheme: dark) {
              pre.mermaid[data-processed] {
                background-color: rgba(255, 255, 255, 0.02);
                border-radius: 0.5rem;
              }
            }
            
            @media (prefers-color-scheme: light) {
              pre.mermaid[data-processed] {
                background-color: rgba(0, 0, 0, 0.02);
                border-radius: 0.5rem;
              }
            }
            
            /* Respect user's color scheme preference */
            [data-theme="dark"] pre.mermaid[data-processed] {
              background-color: rgba(255, 255, 255, 0.02);
              border-radius: 0.5rem;
            }
            
            [data-theme="light"] pre.mermaid[data-processed] {
              background-color: rgba(0, 0, 0, 0.02);
              border-radius: 0.5rem;
            }
          `,document.head.appendChild(l),e();