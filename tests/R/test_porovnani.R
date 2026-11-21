# porovnání výsledku třídy DataNewton s původním kódem z data/newton_one.Rmd
suppressPackageStartupMessages({
  library(R6); library(dplyr); library(jsonlite); library(lubridate)
  library(tibble); library(tidyr); library(purrr)
})
source("src/R/data_newton.R")

soubor <- "data/torando_spojene_Gemma4-12b.jsonl"
typy_ner <- c("DATE", "FAC", "GPE", "LOC", "ORG", "PER")

# ---- původní kód z Rmd ----
zpravy_rmd <- stream_in(file(soubor), pagesize = 10000) %>%
  mutate(ID = row_number())
zpravy_rmd <- zpravy_rmd %>%
  mutate(`Datum publikování` = as.Date(parse_date_time(
    x = `Datum publikování`, orders = c("Ymd", "dmy"), trunc = 2)))
zpravy_rmd <- zpravy_rmd %>%
  mutate(Paywall = {
    p <- tolower(trimws(as.character(Paywall)))
    case_when(
      p %in% c("true", "ano", "1", "yes") ~ TRUE,
      p %in% c("false", "ne", "0", "no")  ~ FALSE,
      TRUE                                ~ NA)
  })
zpravy_rmd <- zpravy_rmd %>%
  mutate(Dosah = as.numeric(ifelse(trimws(as.character(Dosah)) == "", NA,
                                   as.character(Dosah))))
zpravy_rmd <- zpravy_rmd %>%
  mutate(across(where(is.character), ~ na_if(trimws(.x), "")))
zpravy_rmd <- zpravy_rmd %>%
  mutate(
    Sentiment = tolower(trimws(Sentiment)),
    sentiment_LLM = tolower(trimws(sentiment_LLM)),
    Sentiment = recode(Sentiment, "negativní" = "negativni",
                                 "pozitivní" = "pozitivni",
                                 "neutrální" = "neutralni"),
    sentiment_LLM = recode(sentiment_LLM, "negativní" = "negativni",
                                      "pozitivní" = "pozitivni",
                                      "neutrální" = "neutralni")
  )
zpravy_rmd <- zpravy_rmd %>% mutate(dezinformace_LLM = tolower(trimws(dezinformace_LLM)))

ner_rmd <- tibble(ID = zpravy_rmd$ID) %>%
  bind_cols(as_tibble(zpravy_rmd$NER_LLM)) %>%
  pivot_longer(cols = all_of(typy_ner), names_to = "typ", values_to = "hodnoty") %>%
  unnest(hodnoty) %>%
  filter(!is.na(hodnoty), hodnoty != "") %>%
  rename(entita = hodnoty)

klicova_slova_rmd <- zpravy_rmd %>%
  select(ID, `klíčová slova_LLM`) %>%
  unnest(`klíčová slova_LLM`, keep_empty = FALSE) %>%
  rename(klicove_slovo = `klíčová slova_LLM`) %>%
  filter(!is.na(klicove_slovo), klicove_slovo != "")
klicova_slova_rmd <- klicova_slova_rmd %>%
  mutate(klicove_slovo_norm = tolower(klicove_slovo))

zdroje_rmd <- data.frame(seq_len(length(sort(unique(zpravy_rmd$Zdroj)))),
                         sort(unique(zpravy_rmd$Zdroj)))
colnames(zdroje_rmd) <- c("ID", "zdroj")

# ---- výsledek třídy ----
d <- DataNewton$new(soubor)

porovnat <- function(nazev, a, b) {
  shoda <- isTRUE(all.equal(as.data.frame(a), as.data.frame(b),
                            check.attributes = FALSE))
  cat(sprintf("%-14s shoda: %-5s (třída %d řádků, Rmd %d řádků)\n",
              nazev, shoda, nrow(a), nrow(b)))
  if (!shoda) print(all.equal(as.data.frame(a), as.data.frame(b)))
  invisible(shoda)
}

vysledky <- c(
  porovnat("zpravy", d$zpravy, zpravy_rmd),
  porovnat("ner", d$ner, ner_rmd),
  porovnat("klicova_slova", d$klicova_slova, klicova_slova_rmd),
  porovnat("zdroje", d$zdroje, zdroje_rmd)
)

cat("\nVšechny tabulky shodné:", all(vysledky), "\n")

# ---- kontrola ostatních souborů s LLM analýzou ----
cat("\n--- ostatní výstupy LLM analýz ---\n")
for (f in c("data/torando_spojene_gpt-oss-20b_v2.jsonl",
            "data/torando_spojene_llama-3_3-8b-instruct-128k-i1_v2.jsonl",
            "data/torando_spojene_ornith_1.5-9b-v2.jsonl",
            "data/torando_spojene_qwen3_8-9b-distill v2.jsonl")) {
  x <- suppressMessages(DataNewton$new(f))
  cat(sprintf("%-62s %d zpráv, %d entit, %d klíč. slov, %d zdrojů\n",
              basename(f), nrow(x$zpravy), nrow(x$ner),
              nrow(x$klicova_slova), nrow(x$zdroje)))
}