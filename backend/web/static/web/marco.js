// Menú lateral (tres rayas) y tema oscuro. Ambos se recuerdan en el navegador.
(() => {
  const raiz = document.documentElement;
  const boton = document.getElementById("btn-menu");
  const velo = document.getElementById("velo");
  const movil = matchMedia("(max-width: 960px)");

  const abierto = () => (movil.matches ? raiz.dataset.menu === "abierto" : raiz.dataset.menu !== "cerrado");

  function pintar() {
    boton.setAttribute("aria-expanded", String(abierto()));
    velo.hidden = !(movil.matches && abierto());
  }

  boton.addEventListener("click", () => {
    if (movil.matches) {
      raiz.dataset.menu = abierto() ? "" : "abierto";
    } else {
      raiz.dataset.menu = abierto() ? "cerrado" : "";
      localStorage.setItem("menu", raiz.dataset.menu || "abierto");
    }
    pintar();
  });
  velo.addEventListener("click", () => { raiz.dataset.menu = ""; pintar(); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && movil.matches && abierto()) { raiz.dataset.menu = ""; pintar(); boton.focus(); }
  });
  movil.addEventListener("change", () => {
    raiz.dataset.menu = !movil.matches && localStorage.getItem("menu") === "cerrado" ? "cerrado" : "";
    pintar();
  });
  pintar();

  const interruptor = document.getElementById("tema-switch");
  interruptor.checked = raiz.dataset.tema === "oscuro";
  interruptor.addEventListener("change", () => {
    raiz.dataset.tema = interruptor.checked ? "oscuro" : "claro";
    localStorage.setItem("tema", raiz.dataset.tema);
  });
})();
