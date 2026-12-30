import { Close } from "@/components/close";
import { Hero } from "@/components/hero";
import { Judge } from "@/components/judge";
import { Nav } from "@/components/nav";
import { Notice } from "@/components/notice";
import { Proof } from "@/components/proof";
import { Report } from "@/components/report";
import { Receipt } from "@/components/receipt";
import { Sort } from "@/components/sort";

export const Home = () => (
  <>
    <Nav />
    <main id="main">
      <Hero /><Receipt /><Judge /><Sort /><Notice /><Report /><Proof />
    </main>
    <Close />
  </>
);
