from florida_scraper.test_load_s3_files import yearly_data

high_val_loans = []
for dat in yearly_data:
    if dat['loan_amount'] > 1000000: high_val_loans.append(dat)



import json
import os

fname = 'florida_scraper/enriched_loans_2017_20260317_224454.json'
with open(fname, 'r') as f:
    rslts = json.load(f)

ucc_hits = []

fivem = 0
for index,lrg_loan in enumerate(rslts['loans']):
    ucc_filings = lrg_loan['ucc_filings']
    borrowers = lrg_loan['borrowers']
    if isinstance(borrowers, list): print(index)
    if ucc_filings:
        ucc_hits.append(lrg_loan)
        if lrg_loan['loan_amount'] > 5000000: fivem += 1
print(len(ucc_hits))
print(fivem)

