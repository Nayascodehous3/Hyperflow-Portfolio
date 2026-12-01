import React from "react";
import ReactDOM from "react-dom/client";
import { ChakraProvider } from "@chakra-ui/react";
import App from "./App";
import "./styles.css";
import { hyperFlowSystem } from "./theme";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ChakraProvider value={hyperFlowSystem}>
      <App />
    </ChakraProvider>
  </React.StrictMode>,
);
