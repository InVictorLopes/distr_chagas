// Chagas | www/app.js
// 1) binding de saída "chagas.echarts": aplica o option montado em app.py
// 2) contador animado nos KPIs (.countup[data-v])
// 3) chips clicáveis: [data-especie] abre a ficha; [data-uf] seleciona o estado

(function () {
  "use strict";

  // ---------------------------------------------------------------- ECharts
  // Revive {__js__: "function(){...}"} em funções de verdade.
  function reviver(x) {
    if (Array.isArray(x)) return x.map(reviver);
    if (x && typeof x === "object") {
      if (Object.prototype.hasOwnProperty.call(x, "__js__")) {
        return new Function("return (" + x.__js__ + ");")();
      }
      const out = {};
      Object.keys(x).forEach((k) => { out[k] = reviver(x[k]); });
      return out;
    }
    return x;
  }

  // Malha das UFs: baixada e registrada uma vez por página.
  let malha = null;
  function registrarMalha() {
    if (!malha) {
      malha = fetch("geo/br_uf.geojson")
        .then((r) => r.json())
        .then((geo) => echarts.registerMap("BR_UF", geo));
    }
    return malha;
  }

  function alvoDe(el) { return el.querySelector(".ec-grafico"); }
  function instancia(el) { const a = alvoDe(el); return a ? echarts.getInstanceByDom(a) : null; }

  // Valor enviado ao Shiny no clique: rótulo do eixo (triggerEvent), campo
  // `clique` do item ou, por último, o nome do item.
  function valorClique(p) {
    if (p.componentType === "xAxis" || p.componentType === "yAxis") return p.value;
    if (p.data && p.data.clique != null) return p.data.clique;
    return p.name || null;
  }

  function mostrarMensagem(el, texto) {
    let msg = el.querySelector(".ec-mensagem");
    if (!msg) {
      msg = document.createElement("div");
      msg.className = "ec-mensagem";
      el.appendChild(msg);
    }
    msg.textContent = texto || "";
    msg.style.display = texto ? "flex" : "none";
    alvoDe(el).style.visibility = texto ? "hidden" : "visible";
  }

  if (window.Shiny && window.echarts) {
    const binding = new Shiny.OutputBinding();
    $.extend(binding, {
      find: (scope) => $(scope).find(".chg-echarts"),

      renderValue: function (el, dados) {
        if (!dados) return;
        if (dados.__mensagem__) {
          const c0 = instancia(el);
          if (c0) c0.clear();
          mostrarMensagem(el, dados.__mensagem__);
          return;
        }
        mostrarMensagem(el, "");

        const usaMapa = dados.__mapa__, clique = dados.__clique__, altura = dados.__altura__;
        ["__mapa__", "__clique__", "__altura__"].forEach((k) => delete dados[k]);
        const opcao = reviver(dados);
        if (altura) el.style.height = altura + "px";

        const aplicar = () => {
          const chart = instancia(el) || echarts.init(alvoDe(el), null, { renderer: "canvas" });
          chart.setOption(opcao, { notMerge: true });
          chart.off("click");
          if (clique) {
            chart.on("click", (p) => {
              const v = valorClique(p);
              // setTimeout: tira o setInputValue de dentro do evento do zrender
              if (v != null) setTimeout(() => Shiny.setInputValue(clique, v, { priority: "event" }), 30);
            });
          }
          if (altura) chart.resize();
          if (!el._observador && window.ResizeObserver) {
            el._observador = new ResizeObserver(() => { const c = instancia(el); if (c) c.resize(); });
            el._observador.observe(el);
          }
        };
        if (usaMapa) registrarMalha().then(aplicar); else aplicar();
      },

      renderError: function (el, err) {
        mostrarMensagem(el, err && err.message ? err.message : "");
      },
      clearError: function (el) { mostrarMensagem(el, ""); },
    });
    Shiny.outputBindings.register(binding, "chagas.echarts");
  }

  // ------------------------------------------------------- contador animado
  function animar(el) {
    const alvo = Number(el.dataset.v);
    if (el.dataset.feito === String(alvo)) return;
    const ini = Number(el.dataset.feito || 0);
    el.dataset.feito = String(alvo);
    const t0 = performance.now(), dur = 650;
    (function passo(t) {
      const p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(ini + (alvo - ini) * e).toLocaleString("pt-BR");
      if (p < 1) requestAnimationFrame(passo);
    })(t0);
  }
  const obs = new MutationObserver(() => document.querySelectorAll(".countup").forEach(animar));
  document.addEventListener("DOMContentLoaded", () => obs.observe(document.body, { childList: true, subtree: true }));

  // ------------------------------------------------------------ chips
  document.addEventListener("click", (ev) => {
    const esp = ev.target.closest("[data-especie]");
    if (esp && window.Shiny) {
      Shiny.setInputValue("ver_especie", esp.dataset.especie, { priority: "event" });
      return;
    }
    const uf = ev.target.closest("[data-uf]");
    if (uf && window.Shiny) Shiny.setInputValue("ir_uf", uf.dataset.uf, { priority: "event" });
  });
})();
