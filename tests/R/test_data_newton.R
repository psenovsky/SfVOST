# test třídy DataNewton
suppressPackageStartupMessages({
  library(R6)
})

source("src/R/data_newton.R")

cat("\n########## 1) Gemma4-12b (soubor z Rmd) ##########\n")
d <- DataNewton$new("data/torando_spojene_Gemma4-12b.jsonl")
print(d)
cat("\nclass(zpravy):", paste(class(d$zpravy), collapse = "/"), "\n")
cat("class(ner):", paste(class(d$ner), collapse = "/"), "\n")
cat("class(klicova_slova):", paste(class(d$klicova_slova), collapse = "/"), "\n")
cat("class(zdroje):", paste(class(d$zdroje), collapse = "/"), "\n")

cat("\n--- ner ---\n")
print(head(d$ner))
cat("\n--- klicova_slova ---\n")
print(head(d$klicova_slova))
cat("\n--- zdroje ---\n")
print(head(d$zdroje, 5))
cat("\n--- typy sloupců ---\n")
print(sapply(d$zpravy, function(x) class(x)[1]))
cat("\n--- NA ---\n")
print(colSums(is.na(d$zpravy)))

cat("\n--- typy NER ---\n")
print(dplyr::count(d$ner, typ, sort = TRUE))
cat("n_distinct(entita):", dplyr::n_distinct(d$ner$entita), "\n")
cat("n_distinct(ID):", dplyr::n_distinct(d$ner$ID), "\n")
cat("bez_entit:\n")
print(d$bez_entit())
cat("\n--- s_metadaty ---\n")
print(head(d$s_metadaty(), 3))

cat("\n--- export zdrojů ---\n")
d$ulozit_zdroje("tests/data/zdroje_test.csv")
print(head(readLines("tests/data/zdroje_test.csv"), 3))

cat("\n########## 2) tornado_spojene.jsonl (bez LLM sloupců) ##########\n")
d2 <- DataNewton$new("data/tornado_spojene.jsonl")
print(d2)
print(head(d2$ner))
print(head(d2$klicova_slova))
print(head(d2$zdroje, 3))
cat("nrow zpravy:", nrow(d2$zpravy), "ncol:", ncol(d2$zpravy), "\n")
print(table(d2$Sentiment, useNA = "ifany"))
print(class(d2$`Datum publikování`))

cat("\n########## 3) tornado3.jsonl (chybí i Manuálně) ##########\n")
d3 <- DataNewton$new("data/tornado3.jsonl")
print(d3)
cat("nrow zpravy:", nrow(d3$zpravy), "\n")

cat("\n########## 4) chybějící soubor ##########\n")
print(try(DataNewton$new("data/neexistuje.jsonl"), silent = TRUE))

cat("\n########## 5) prehled() ##########\n")
d$prehled()

cat("\nHOTOVO\n")