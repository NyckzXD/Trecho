import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
// Inter variável com ajuste óptico (eixos wght + opsz), empacotada no build: nada vem da internet, então funciona offline
import "@fontsource-variable/inter/opsz.css";
import "./styles.css";
import { iniciarRevelacao } from "./revelar";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

iniciarRevelacao(document.getElementById("root")!);
