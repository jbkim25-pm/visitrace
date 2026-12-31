import { createRoot } from "react-dom/client";
import { App as NativeApp } from "@capacitor/app";
import App from "./App";
import { IS_APP } from "./api";
import { clearSharedFiles } from "./files";
import "./styles.css";

if (IS_APP) {
  void clearSharedFiles();
  void NativeApp.addListener("backButton", ({ canGoBack }) => (canGoBack ? history.back() : NativeApp.minimizeApp()));
}
createRoot(document.getElementById("root")!).render(<App />);
