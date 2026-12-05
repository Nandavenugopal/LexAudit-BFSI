# LexAudit-BFSI — Milestone 3: Exploratory Data Analysis

## 1. Dataset overview

- Total records: 19,495,305
- Unique complaint IDs: 19,495,305
- Duplicate complaint ID rows: 0
- Earliest received date: 2011-12-01 00:00:00
- Latest received date: 2026-11-27 00:00:00
- Distinct received dates: 5,474

## 2. Column schema

| Column | Type |
|---|---|
| date_received | TIMESTAMP |
| product | VARCHAR |
| sub_product | VARCHAR |
| issue | VARCHAR |
| sub_issue | VARCHAR |
| company_public_response | VARCHAR |
| company | VARCHAR |
| state | VARCHAR |
| zip_code | VARCHAR |
| tags | VARCHAR |
| submitted_via | VARCHAR |
| date_sent_to_company | TIMESTAMP |
| company_response_to_consumer | VARCHAR |
| timely_response | VARCHAR |
| complaint_id | VARCHAR |

## 3. Missing-value analysis

| Column | Missing records | Missing % |
|---|---:|---:|
| date_received | 0 | 0.0000% |
| product | 0 | 0.0000% |
| sub_product | 235,275 | 1.2068% |
| issue | 6 | 0.0000% |
| sub_issue | 953,592 | 4.8914% |
| company_public_response | 8,707,392 | 44.6640% |
| company | 0 | 0.0000% |
| state | 64,098 | 0.3288% |
| zip_code | 3,977 | 0.0204% |
| tags | 18,652,126 | 95.6750% |
| submitted_via | 0 | 0.0000% |
| date_sent_to_company | 0 | 0.0000% |
| company_response_to_consumer | 21 | 0.0001% |
| timely_response | 0 | 0.0000% |
| complaint_id | 0 | 0.0000% |

## 4. Candidate target distribution

| Target | Records | Percentage |
|---|---:|---:|
| Yes | 19,380,199 | 99.4096% |
| No | 115,106 | 0.5904% |

## 5. Yearly complaint and outcome trends

| Year | Complaints | Untimely | Untimely % |
|---:|---:|---:|---:|
| 2011 | 2,536 | 251 | 9.8975% |
| 2012 | 72,368 | 2,507 | 3.4642% |
| 2013 | 108,214 | 1,265 | 1.1690% |
| 2014 | 152,908 | 3,498 | 2.2877% |
| 2015 | 168,272 | 4,621 | 2.7461% |
| 2016 | 191,292 | 6,497 | 3.3964% |
| 2017 | 242,745 | 6,796 | 2.7996% |
| 2018 | 257,130 | 4,403 | 1.7124% |
| 2019 | 277,239 | 4,149 | 1.4965% |
| 2020 | 444,212 | 4,555 | 1.0254% |
| 2021 | 495,940 | 6,161 | 1.2423% |
| 2022 | 800,245 | 5,115 | 0.6392% |
| 2023 | 1,292,041 | 5,513 | 0.4267% |
| 2024 | 2,734,251 | 7,718 | 0.2823% |
| 2025 | 5,442,923 | 24,509 | 0.4503% |
| 2026 | 6,812,989 | 27,548 | 0.4043% |

## 6. Product distribution — top 20

| Product | Complaints | Untimely | Untimely % |
|---|---:|---:|---:|
| Credit reporting or other personal consumer reports | 13,799,863 | 14,097 | 0.1022% |
| Credit reporting, credit repair services, or other personal consumer reports | 2,163,768 | 8,031 | 0.3712% |
| Debt collection | 1,247,852 | 43,997 | 3.5258% |
| Mortgage | 468,529 | 9,205 | 1.9647% |
| Checking or savings account | 416,708 | 3,899 | 0.9357% |
| Credit card | 366,425 | 2,605 | 0.7109% |
| Credit card or prepaid card | 206,356 | 2,432 | 1.1785% |
| Money transfer, virtual currency, or money service | 200,248 | 3,380 | 1.6879% |
| Credit reporting | 140,426 | 291 | 0.2072% |
| Student loan | 137,174 | 15,193 | 11.0757% |
| Vehicle loan or lease | 108,863 | 1,987 | 1.8252% |
| Bank account or service | 86,198 | 2,221 | 2.5766% |
| Payday loan, title loan, personal loan, or advance loan | 42,982 | 1,946 | 4.5275% |
| Consumer Loan | 31,559 | 1,195 | 3.7866% |
| Payday loan, title loan, or personal loan | 30,614 | 1,575 | 5.1447% |
| Prepaid card | 24,659 | 1,238 | 5.0205% |
| Debt or credit management | 11,125 | 972 | 8.7371% |
| Payday loan | 5,528 | 584 | 10.5644% |
| Money transfers | 5,354 | 146 | 2.7269% |
| Other financial service | 1,056 | 110 | 10.4167% |

## 7. Issue distribution — top 20

| Product | Issue | Complaints | Untimely % |
|---|---|---:|---:|
| Credit reporting or other personal consumer reports | Incorrect information on your report | 7,904,794 | 0.0931% |
| Credit reporting or other personal consumer reports | Improper use of your report | 3,189,559 | 0.1035% |
| Credit reporting or other personal consumer reports | Problem with a company's investigation into an existing problem | 2,580,119 | 0.0888% |
| Credit reporting, credit repair services, or other personal consumer reports | Incorrect information on your report | 1,014,584 | 0.4164% |
| Credit reporting, credit repair services, or other personal consumer reports | Problem with a credit reporting company's investigation into an existing problem | 577,518 | 0.3129% |
| Credit reporting, credit repair services, or other personal consumer reports | Improper use of your report | 510,337 | 0.2779% |
| Debt collection | Attempts to collect debt not owed | 509,932 | 2.4848% |
| Checking or savings account | Managing an account | 243,734 | 0.9683% |
| Debt collection | Written notification about debt | 239,984 | 2.3356% |
| Debt collection | Took or threatened to take negative or legal action | 153,442 | 5.3121% |
| Debt collection | False statements or representation | 129,733 | 3.7716% |
| Mortgage | Trouble during payment process | 116,799 | 1.6028% |
| Mortgage | Loan modification,collection,foreclosure | 112,294 | 1.9048% |
| Credit reporting | Incorrect information on credit report | 102,681 | 0.2074% |
| Debt collection | Communication tactics | 79,479 | 4.9887% |
| Mortgage | Loan servicing, payments, escrow account | 77,308 | 1.9222% |
| Money transfer, virtual currency, or money service | Other transaction problem | 73,033 | 0.7873% |
| Credit card | Problem with a purchase shown on your statement | 69,341 | 0.6966% |
| Student loan | Dealing with your lender or servicer | 68,042 | 14.7894% |
| Mortgage | Struggling to pay mortgage | 65,950 | 1.2722% |

## 8. Company distribution — top 20

| Company | Complaints | Untimely | Untimely % |
|---|---:|---:|---:|
| TRANSUNION INTERMEDIATE HOLDINGS, INC. | 5,391,285 | 324 | 0.0060% |
| EQUIFAX, INC. | 5,178,671 | 1,776 | 0.0343% |
| Experian Information Solutions Inc. | 4,871,358 | 93 | 0.0019% |
| BANK OF AMERICA, NATIONAL ASSOCIATION | 192,504 | 4,462 | 2.3179% |
| JPMORGAN CHASE & CO. | 181,279 | 96 | 0.0530% |
| CAPITAL ONE FINANCIAL CORPORATION | 179,649 | 88 | 0.0490% |
| WELLS FARGO & COMPANY | 179,241 | 3,812 | 2.1267% |
| CITIBANK, N.A. | 146,898 | 371 | 0.2526% |
| SYNCHRONY FINANCIAL | 86,938 | 705 | 0.8109% |
| LEXISNEXIS | 76,174 | 679 | 0.8914% |
| Resurgent Capital Services L.P. | 75,828 | 14 | 0.0185% |
| Block, Inc. | 73,970 | 995 | 1.3451% |
| ENCORE CAPITAL GROUP INC. | 71,620 | 31 | 0.0433% |
| Portfolio Recovery Associates, LLC | 69,723 | 722 | 1.0355% |
| AMERICAN EXPRESS COMPANY | 62,286 | 146 | 0.2344% |
| CBC Companies, Inc. | 61,327 | 12 | 0.0196% |
| CL Holdings LLC | 59,769 | 9 | 0.0151% |
| U.S. BANCORP | 51,447 | 91 | 0.1769% |
| NAVY FEDERAL CREDIT UNION | 51,238 | 10 | 0.0195% |
| Bread Financial Holdings, Inc. | 50,656 | 4 | 0.0079% |

## 9. Categorical cardinality

| Column | Distinct non-null values |
|---|---:|
| product | 21 |
| sub_product | 86 |
| issue | 179 |
| sub_issue | 272 |
| company | 8,234 |
| state | 63 |
| submitted_via | 6 |
| tags | 3 |

## 10. Prediction-time and leakage assessment

| Field | Assessment | Reason |
|---|---|---|
| timely_response | TARGET | This is the candidate historical outcome label. Never use it as an input feature. |
| date_sent_to_company | EXCLUDE FROM INTAKE MODEL | A routing/processing date that may only be known after complaint submission. |
| company_response_to_consumer | EXCLUDE FROM INTAKE MODEL | Records the company's response outcome and is not available at complaint intake. |
| company_public_response | EXCLUDE FROM INTAKE MODEL | A response-related field recorded during or after complaint processing. |
| complaint_id | EXCLUDE | Identifier, not a legitimate predictive feature. |
| date_received | CONDITIONAL FEATURE | Available at intake; derive calendar features only, and validate temporal drift. |
| product | POTENTIAL INTAKE FEATURE | Complaint classification field; confirm its availability at prediction time. |
| sub_product | POTENTIAL INTAKE FEATURE | Complaint classification field; audit missingness and category drift. |
| issue | POTENTIAL INTAKE FEATURE | Complaint classification field; confirm intake-time availability. |
| sub_issue | POTENTIAL INTAKE FEATURE | Complaint classification field; audit missingness and category drift. |
| company | CONDITIONAL FEATURE | Potentially available at intake, but may create company memorization and historical drift. |
| state | CONDITIONAL FEATURE | Geographic information; assess privacy, fairness and subgroup performance. |
| zip_code | EXCLUDE INITIALLY | Fine-grained geographic information introduces privacy and geographic-bias concerns. |
| tags | EXCLUDE PENDING PROVENANCE | Timing and meaning of tags are not established; do not assume they are available at intake. |
| submitted_via | CONDITIONAL FEATURE | Submission channel may be known at intake; confirm source semantics. |

## 11. Visualizations

- `monthly_complaint_volume.png`
- `yearly_complaint_volume.png`
- `top_products.png`
- `untimely_response_by_year.png`

## 12. Interpretation and limitations

- This is an observational complaint database, not a representative sample of all consumer experiences.
- The target is a historical company-response outcome, not a legal violation label.
- Historical volume and outcome rates may change over time.
- The latest calendar month may be incomplete.
- Company identity may introduce memorization and temporal drift.
- Fields recorded after complaint intake must not be used for intake-time prediction.
- Narrative-based analysis is not supported by this 15-column export.
- Product and issue associations are descriptive and do not establish causation.

All statistics above are computed from the ingested CFPB Parquet dataset.
