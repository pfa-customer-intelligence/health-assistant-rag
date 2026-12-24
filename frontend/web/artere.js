// Artère 3D (shader WebGL) et courbe de pouls. Aucun appel réseau ici.

const VS = 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}';
const FS = `precision highp float;
uniform vec2 R,C;uniform float Z,T,P;
float h(float n){return fract(sin(n*91.345)*47453.5453);}
vec2 path(float z){return vec2(sin(z*.21)*.55+sin(z*.09)*.5,cos(z*.17)*.42);}
mat2 r2(float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}
float smin(float a,float b,float k){float t=clamp(.5+.5*(b-a)/k,0.,1.);return mix(b,a,t)-k*t*(1.-t);}
float cell(vec3 p){float t=length(vec2(length(p.xy)-.215,p.z))-.092;float d=max(length(p.xy)-.23,abs(p.z)-.035)-.012;return smin(t,d,.07);}
float wall(vec3 p){float a=atan(p.y,p.x);float r=1.62+.07*P;r+=.035*sin(a*7.+p.z*.6)+.022*sin(a*13.-p.z*1.3)+.03*sin(p.z*2.1+sin(a*3.));return r-length(p.xy);}
vec2 map(vec3 p){p.xy-=path(p.z);float w=wall(p);float L=1.3;float id=floor(p.z/L);float lz=mod(p.z,L)-L*.5;float m=9.,k=9.;
for(int i=0;i<2;i++){float f=float(i);float s=id*7.+f*3.1;float an=h(id*3.7)*6.283+f*(2.3+1.4*h(id+.5))+T*.05;float ra=.96+.24*h(s+1.7);float sc=.74+.38*h(s+6.);vec3 q=vec3(p.xy-ra*vec2(cos(an),sin(an)),lz-(h(s+4.)-.5)*.3);
q.yz=r2(h(s+2.)*6.+T*(.25+.3*h(s+5.)))*q.yz;q.xz=r2(h(s+3.)*6.+T*.22)*q.xz;m=min(m,cell(q/sc)*sc);
float b=h(s+8.)*6.283+T*.09;vec3 e=vec3(p.xy-(.5+.8*h(s+9.))*vec2(cos(b),sin(b)),lz-(h(s+10.)-.5)*.9);k=min(k,length(e)-.010-.012*h(s+11.));}
vec2 r=w<m?vec2(w,0.):vec2(m,1.);return k<r.x?vec2(k,2.):r;}
vec3 nor(vec3 p){vec2 e=vec2(.004,0.);return normalize(vec3(map(p+e.xyy).x-map(p-e.xyy).x,map(p+e.yxy).x-map(p-e.yxy).x,map(p+e.yyx).x-map(p-e.yyx).x));}
void main(){vec2 u=(gl_FragCoord.xy-R*.5)/R.y-C;
vec3 o=vec3(path(Z),Z);vec3 f=normalize(vec3(path(Z+3.),Z+3.)-o);vec3 x=normalize(cross(vec3(0,1,0),f)),y=cross(f,x);
vec3 d=normalize(f*.82+x*u.x+y*u.y);float t=.45;vec2 m=vec2(1.,0.);
for(int i=0;i<84;i++){m=map(o+d*t);if(m.x<.0025*t||t>14.)break;t+=min(m.x*.8,.3);}
vec3 fog=vec3(1.,.952,.925);vec3 p=o+d*t;vec3 n=nor(p);float dif=.5+.5*dot(n,normalize(-d+vec3(.2,.7,.1)));float ah=.5+.5*dot(n,f);float rim=pow(1.-max(dot(n,-d),0.),2.6);
vec3 c;
if(m.y>1.5){c=vec3(1.,.93,.86);}else if(m.y>.5){c=mix(vec3(.56,.06,.15),vec3(.92,.34,.35),dif);c=mix(c,vec3(1.,.56,.48),pow(ah,3.)*.35);c+=rim*vec3(.95,.55,.48)*.55;float sp=pow(max(dot(reflect(d,n),normalize(vec3(.3,.8,-.4))),0.),26.);c+=sp*.45;}
else{vec3 q=p;q.xy-=path(q.z);float a=atan(q.y,q.x);float v=smoothstep(.93,1.,sin(a*5.+sin(q.z*.7)*1.4+q.z*.25))*.5+smoothstep(.96,1.,sin(a*11.-q.z*.5+sin(q.z*1.7)))*.35;
c=mix(vec3(.80,.27,.36),vec3(1.,.70,.64),dif);c=mix(c,vec3(.66,.18,.29),v*.55);c+=rim*vec3(1.,.72,.64)*.28;}
c+=(1.-ah)*0.;float g=1.-exp(-pow(t*.13,1.6));c=mix(c,fog,clamp(g,0.,1.));
c+=fog*.05*P;float vg=dot(u+C,u+C);c*=mix(vec3(1.),vec3(.97,.78,.80),smoothstep(.12,.95,vg));c+=(fract(sin(dot(gl_FragCoord.xy,vec2(12.98,78.23)))*43758.54)-.5)*.012;gl_FragColor=vec4(pow(clamp(c,0.,1.),vec3(.94)),1.);}`;

const pouls = (x) => {
  x -= Math.floor(x);
  const g = (m, s, k) => k * Math.exp(-(((x - m) / s) ** 2));
  return g(.16, .07, 1) + g(.30, .10, .48) + g(.47, .07, .30) + g(.62, .16, .14);
};
const VITESSES = { accueil: .8, attente: .8, volet: .45 };
const IMAGES_PAR_SECONDE_GENERATION = 30;
const RESOLUTION_MIN = .32;

/** Dessine l'artère dans `canvas`. Sans WebGL, le dégradé CSS placé derrière reste visible. */
export function creerArtere(canvas) {
  const reduit = matchMedia('(prefers-reduced-motion: reduce)');
  const souris = { x: 0, y: 0 };
  const e = { mode: 'accueil', generation: false, z: 4, vitesse: .7, x: 0, y: 0, resolution: .8, elan: 7, lent: 0, phase: 0 };
  let gl = null, u = {}, image = 0, dernier = 0;

  function preparer() {
    gl = canvas.getContext('webgl', { antialias: false, alpha: false, preserveDrawingBuffer: true });
    if (!gl) return abandonner();
    const programme = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, VS], [gl.FRAGMENT_SHADER, FS]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source); gl.compileShader(shader); gl.attachShader(programme, shader);
    }
    gl.linkProgram(programme);
    if (!gl.getProgramParameter(programme, gl.LINK_STATUS)) return abandonner();
    gl.useProgram(programme);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const a = gl.getAttribLocation(programme, 'a');
    gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
    u = Object.fromEntries(['R', 'C', 'Z', 'T', 'P'].map((nom) => [nom, gl.getUniformLocation(programme, nom)]));
  }

  function abandonner() { gl = null; canvas.hidden = true; }

  function courbe(fixe) {
    for (const trace of document.querySelectorAll('[data-courbe]')) {
      if (!trace.getClientRects().length) continue;
      let d = '';
      for (let i = 0; i <= 130; i++) {
        d += (i ? 'L' : 'M') + i * 4 + ' ' + (102 - 84 * pouls((fixe ? 0 : e.phase) + (i - 130) / 48)).toFixed(1);
      }
      trace.setAttribute('d', d);
    }
  }

  function dessiner(n, fixe) {
    const dt = fixe ? 0 : Math.min(.05, (n - dernier) / 1000);
    if (!fixe) {
      e.lent = !e.generation && n - dernier > 34 ? e.lent + 1 : Math.max(0, e.lent - 1);
      if (e.lent > 40 && e.resolution > RESOLUTION_MIN) { e.resolution -= .1; e.lent = 0; }
      dernier = n;
    }
    const k = fixe ? 1 : 1 - Math.exp(-dt * 2.2), large = innerWidth > 1080;
    e.elan *= fixe ? 0 : Math.exp(-dt * 1.9);
    e.vitesse += (VITESSES[e.mode] - e.vitesse) * k;
    e.x += ((e.mode === 'volet' && large ? -.46 : 0) + souris.x * .05 - e.x) * k;
    e.y += (souris.y * .04 - e.y) * k;
    e.phase += dt * (e.generation ? 1.35 : 1);
    if (e.generation) courbe(fixe);
    // Mesuré le 24 décembre 2026 : l'artère animée allongeait la réponse de 22 % (130,1 s contre 106,4 s).
    // Elle reste donc figée pendant une génération ; seule la courbe continue.
    if (!gl || (e.generation && !fixe)) return;
    const p = pouls(e.phase);
    e.z += dt * (e.vitesse + e.elan) * (.75 + .5 * p);
    const w = Math.max(2, Math.round(canvas.clientWidth * e.resolution));
    const h = Math.max(2, Math.round(canvas.clientHeight * e.resolution));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    gl.viewport(0, 0, w, h);
    gl.uniform2f(u.R, w, h); gl.uniform2f(u.C, e.x, e.y); gl.uniform1f(u.Z, e.z);
    gl.uniform1f(u.T, fixe ? 2 : n / 1000 % 1000); gl.uniform1f(u.P, fixe ? .3 : p);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  function boucle(n) {
    image = requestAnimationFrame(boucle);
    if (e.generation && n - dernier < 1000 / IMAGES_PAR_SECONDE_GENERATION - 3) return;
    dessiner(n, false);
  }

  function demarrer() {
    cancelAnimationFrame(image);
    if (document.hidden) return;
    if (reduit.matches) { dessiner(0, true); return; }
    dernier = performance.now();
    image = requestAnimationFrame(boucle);
  }

  function rafraichir() { if (reduit.matches && !document.hidden) requestAnimationFrame(() => dessiner(0, true)); }

  preparer();
  canvas.addEventListener('webglcontextlost', (evt) => { evt.preventDefault(); abandonner(); });
  addEventListener('mousemove', (evt) => { souris.x = evt.clientX / innerWidth - .5; souris.y = .5 - evt.clientY / innerHeight; });
  addEventListener('resize', rafraichir);
  document.addEventListener('visibilitychange', demarrer);
  reduit.addEventListener('change', demarrer);
  demarrer();

  return {
    mode(nom) { if (nom !== e.mode) e.elan = 3; e.mode = nom; rafraichir(); },
    generation(active) { e.generation = active; rafraichir(); },
  };
}
