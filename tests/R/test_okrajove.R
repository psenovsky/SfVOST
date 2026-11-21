# test třídy DataNewton – okrajové případy
suppressPackageStartupMessages(library(R6))
source("src/R/data_newton.R")

cat("########## okrajové případy ##########\n")
d <- DataNewton$new("tests/data/okrajove_priklady.jsonl")
print(d)

cat("\n--- zpravy (vybrané sloupce) ---\n")
print(as.data.frame(d$zpravy[, c("ID", "Datum publikování", "Paywall", "Dosah",
                                 "Sentiment", "sentiment_LLM", "dezinformace_LLM",
                                 "Manuálně", "Název", "Zdroj")]))

cat("\n--- ner ---\n")
print(d$ner)
cat("\n--- klicova_slova ---\n")
print(d$klicova_slova)
cat("\n--- zdroje (prázdný Zdroj se vynechá) ---\n")
print(d$zdroje)
cat("\n--- bez_entit ---\n")
print(d$bez_entit())
cat("\n--- s_metadaty ---\n")
print(d$s_metadaty())

cat("\n--- kontrola typů prázdných tabulek ---\n")
d2 <- DataNewton$new("data/tornado_spojene.jsonl")
print(sapply(d2$klicova_slova, function(x) class(x)[1]))
print(sapply(d2$ner, function(x) class(x)[1]))
print(sapply(d2$ner, function(x) class(x)[1]))

cat("\n--- kontrola klicovych slov (soubor z Rmd) ---\n")
d3 <- DataNewton$new("data/torando_spojene_Gemma4-12b.jsonl")
cat("výskytů:", nrow(d3$klicova_slova),
    " různých:", dplyr::n_distinct(d3$klicova_slova$klicove_slovo),
    " norm:", dplyr::n_distinct(d3$klicova_slova$klicove_slovo_norm),
    " článků:", dplyr::n_distinct(d3$klicova_slova$ID), "\n")
cat("bez klíčových slov:", setdiff(d3$zpravy$ID, d3$klicova_slova$ID), "\n")

cat("\n########## prázdný soubor ##########\n")
d4 <- try(DataNewton$new("tests/data/prazdny.jsonl"), silent = TRUE)
if (!inherits(d4, "try-error")) {
  print(d4)
  print(d4$ner)
  print(d4$klicova_slova)
  print(d4$zdroje)
  d4$prehled()
}

cat("\nHOTOVO\n")