import { useNavigate } from "react-router-dom";
import Disclaimer from "../Disclaimer";
import FundSearch from "./FundSearch";
import css from "./funds.module.css";
import MyFunds from "./MyFunds";
import Rankings from "./Rankings";
import { fundPath } from "./words";

export default function Funds() {
  const navigate = useNavigate();
  return (
    <div className="page-frame">
      <header className={css.indexHead}>
        <h1 className="page-title">Mutual funds</h1>
        <p className="page-lead">Look up any open fund in India, set it against its category, and keep track of the ones you hold.</p>
        <FundSearch onPick={(f) => navigate(fundPath(f.code))} />
      </header>
      <MyFunds />
      <Rankings />
      <Disclaimer />
    </div>
  );
}
