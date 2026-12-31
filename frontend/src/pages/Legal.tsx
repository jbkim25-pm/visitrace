import { marked } from "marked";
import { Link } from "react-router-dom";
import privacy from "../legal/privacy.md?raw";
import terms from "../legal/terms.md?raw";

export default function Legal({ kind }: { kind: "privacy" | "terms" }) {
  return (
    <div className="legal">
      <h1>{kind === "privacy" ? "개인정보 처리방침" : "서비스 이용약관"}</h1>
      <div dangerouslySetInnerHTML={{ __html: marked.parse(kind === "privacy" ? privacy : terms, { async: false }) }} />
      <p><Link to="/">처음 화면으로</Link></p>
    </div>
  );
}
