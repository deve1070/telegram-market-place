import { Suspense } from "react";
import EndBand from "@/components/EndBand";
import { getPlans } from "@/lib/bot";
import type { Dict } from "@/lib/dict";
import { meta, pageLang } from "@/lib/page";
import Calculator from "./Calculator";

export async function generateMetadata() {
  const { lang, t } = await pageLang();
  return meta(lang, "/calculator", t.calculator.title, t.calculator.lead);
}

export default async function CalculatorPage() {
  const { t } = await pageLang();
  return (
    <>
      <section className="band">
        <div className="wrap">
          <h1>{t.calculator.title}</h1>
          <p className="lead">{t.calculator.lead}</p>
          <Suspense fallback={null}>
            <WithPlan t={t} />
          </Suspense>
        </div>
      </section>
      <EndBand t={t} />
    </>
  );
}

/** Compares the estimate with the cheapest paid plan, read from the bot. */
async function WithPlan({ t }: { t: Dict }) {
  const plan = (await getPlans())?.plans.find((p) => p.price > 0);
  const c = t.calculator;
  return (
    <Calculator
      t={{
        orders: c.orders,
        price: c.price,
        lost: c.lost,
        result: c.result("{amount}"),
        compare: plan ? c.compare(plan.name, plan.price) : null,
        note: c.note,
      }}
    />
  );
}
