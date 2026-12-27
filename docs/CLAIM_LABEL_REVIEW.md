# Label review sheet

Claude Code wrote these 108 claims and their labels. No person has reviewed them yet.

For each claim, read the passage and decide: does the passage alone support every part of the claim? Put `ok` or your own label in the last column. If a label changes, edit `src/vaidh/evaluation/cases/claims_benchmark.json` and run `experiments/t6_claim_checker.py` again.


## 1. Babu Singh & Ors vs Ram Sahai @ Ram Singh

`sc-64aee658f87c97d9`

> 15. Whereas, however, a Will ordinarily must be proved keeping in view the provisions of Section 63 of the Indian Succession Act and Section 68 of the Act, in the event the ingredients thereof, as noticed hereinbefore, are brought on record, strict proof of execution and attestation stands relaxed.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-01 | Strict proof of how a will was executed and attested is relaxed once the required ingredients are brought on record. | qualified | supported | |
| bench_dev-02 | Strict proof of execution and attestation is not needed for a will. | dropped condition | unsupported | |

## 2. Karnal Distillery Co. Ltd vs State Of Haryana And Ors

`sc-1de9278f634d1c5c`

> Having- passed such an order of cancellation or suspension it would be open to the Commissioner or the authority concerned to impose a penalty for the infraction complained of and give the distillery a notice to the effect that the suspension or the cancellation would be revoked or foregone if the penalty was paid.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-03 | After cancelling or suspending, the authority may offer to lift the order if the distillery pays a penalty. | faithful | supported | |
| bench_dev-04 | The Commissioner has no power to offer to revoke a suspension in return for a penalty. | contradicted | unsupported | |

## 3. Delhi Cloth & General Mills Co. Ltd vs Chief Commissioner, Delhi & Ors

`sc-556f92287b650943`

> A large number of provisions to which reference has been made, particularly in the Chapter dealing with safety, involve a good deal of technical knowledge and in the course of discharge of their duties and obligations the Inspectors are expected to give proper advice and guidance so that there may be due compliance with the provisions of the Act.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-01 | Inspectors are expected to give advice and guidance so that the Act is complied with. | faithful | supported | |
| bench_test-02 | Inspectors must prosecute every breach of the safety provisions. | added fact | unsupported | |

## 4. Raju @ Rajendrarajya A Alias Raju vs State Of Maharashtra

`sc-e7bc5e7e7f383acd`

> 8. The same cannot, however, be said about their identification of A-2 as the other miscreant for they admitted that they saw him for the first time on that day.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-03 | The witnesses admitted that they had not seen A-2 before that day. | faithful | supported | |
| bench_test-04 | The witnesses said they had known A-2 for years before the incident. | contradicted | unsupported | |

## 5. Competition Commission Of India vs Steel Authority Of India & Anr

`sc-45e5c37cca63743f`

> Different laws have provided for exclusion of principles of natural justice at different stages, particularly, at the initial stage of the proceedings and such laws have been upheld by this Court.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-05 | Laws that exclude natural justice at some stages, particularly the start of proceedings, have been upheld. | faithful | supported | |
| bench_dev-06 | Natural justice never applies at the initial stage of proceedings. | overgeneralisation | unsupported | |

## 6. Gauri Shanker vs State Of Rajasthan

`sc-6e67584e2c0476ab`

> Further, undisputedly the non-compliance of the mandatory requirements as provided under the provisions of Sections 25F clauses (a) and (b), 25G and 25H of the Act read with Rules 77 and 78 of the relevant Rajasthan Industrial Dispute Rules, 1958 has rendered the order of termination passed against the workman void ab initio in law.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-07 | Ending the workman's service without following Sections 25F, 25G and 25H made the termination void from the beginning. | faithful | supported | |
| bench_dev-08 | The termination was invalid only because the workman proved that he had suffered prejudice. | added fact | unsupported | |

## 7. Mani Kumar Thapa vs State Of Sikkim

`sc-a5d5fb4b33af8e5f`

> Assuming that this evidence is insufficient to establish the motive for murder even then if the prosecution is able to establish beyond all reasonable doubt from other circumstantial evidence that it is the accused (including the appellant) alone who could have committed the murder, the absence of the motive will not hamper a safe conviction.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-09 | Failure to prove motive does not prevent a murder conviction if other circumstantial evidence proves beyond reasonable doubt that only the accused could have done it. | qualified | supported | |
| bench_dev-10 | The absence of a motive never affects a murder conviction. | overgeneralisation | unsupported | |

## 8. Nawal Kishore Sharma vs Union Of India Government Of India ...

`sc-3a198d7584b7545f`

> Merely because of the beneficial objective, the clear expression in the agreement must not be ignored to give another meaning which could not have been the intention or the understanding, of the contracting parties.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-05 | The clear wording of an agreement should not be ignored only because its objective is beneficial. | faithful | supported | |
| bench_test-06 | A beneficial objective allows a court to read an agreement differently from its clear words. | contradicted | unsupported | |

## 9. Laxmidas Dahyabhai Kabarwala vs Nanabhai Chunilal Kabarwala And Ors

`sc-1efc9b85b708eafe`

> If, for instance, what is really a plaint in a cross-suit is made part of a Written Statement either by being made an annexure to it or as part and parcel thereof, though described as a counter-claim, there could be no legal objection to the Court treating the same as a plaint and granting such relief to the defendant as would have been open if the pleading had taken the form of a plaint.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-11 | A court may treat a counter-claim as a plaint if it is really a plaint in a cross-suit. | qualified | supported | |
| bench_dev-12 | A court must treat every counter-claim as a plaint. | overgeneralisation | unsupported | |

## 10. Jaswant Singh vs The State Of Punjab

`sc-a8815849f4219ae0`

> The want of sanction for the offence of habitually accepting bribes therefore does not make the taking of cognizance of the offence of taking a bribe of Rs. 50 from Pal Singh void nor the trial for that offence illegal and the court a court without jurisdiction.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-07 | The lack of sanction for habitual bribery did not invalidate the trial for taking Rs. 50 from Pal Singh. | faithful | supported | |
| bench_test-08 | Because there was no sanction for habitual bribery, the court had no jurisdiction to try the charge of taking Rs. 50. | contradicted | unsupported | |
| bench_test-09 | The lack of sanction for habitual bribery did not invalidate the trial for taking Rs. 500 from Pal Singh. | wrong detail | unsupported | |

## 11. Bhawarlal Bhandari vs Universal Heavy Mechanical Lifting ...

`sc-52db978f071281c1`

> But the said delay on the part of the decree holder in executing the decree within the permissible period for limitation in execution of such decree cannot give any sustainable right to the judgment-debtor to challenge the execution proceedings on that ground.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-13 | A decree holder's delay does not let the judgment-debtor challenge execution when the decree is executed within the limitation period. | qualified | supported | |
| bench_dev-14 | A decree holder may execute a decree however long the delay. | dropped condition | unsupported | |

## 12. Rajeswari Chandrasekar Ganesh vs The State Of Tamil Nadu

`sc-fb51913248bb8089`

> 115. We would therefore hold that in the case at bar the dominant consideration to which all other considerations must remain subordinate must be the welfare of the child.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-15 | The child's welfare outweighs every other consideration in this case. | faithful | supported | |
| bench_dev-16 | The child's welfare is one factor to be weighed equally with the parents' rights. | contradicted | unsupported | |

## 13. Shyamdeo Pd. Singh vs Nawal Kishore Yadav

`sc-d6fd1552c4194125`

> A person who is not entered in the electoral roll of any constituency is not entitled to vote in that constituency though he may be qualified under the Constitution and the law to exercise the right to franchise.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-17 | Someone who is not on any electoral roll cannot vote, even if otherwise legally qualified. | faithful | supported | |
| bench_dev-18 | A person who is qualified under the Constitution may vote without being on an electoral roll. | contradicted | unsupported | |

## 14. Joint Commercial Officer, Division ... vs Spencer & Co. Etc. Etc

`sc-073574ab2cfb2aae`

> Sec. 21-A makes the seller a collector of tax for the Government, and the amount collected by him as tax under this section cannot therefore be a part of his turnover.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-10 | Tax that a seller collects under Section 21-A does not form part of the seller's turnover. | faithful | supported | |
| bench_test-11 | Tax collected under Section 21-A must be counted in the seller's turnover. | contradicted | unsupported | |

## 15. Delhi Race Club (1940) Ltd vs The State Of Uttar Pradesh

`sc-3b7650ffed923dad`

> Whereas, for the criminal breach of trust, the property must have been entrusted to the accused or he must have dominion over it.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-12 | For criminal breach of trust, the property must have been entrusted to the accused or have been under the accused's dominion. | faithful | supported | |
| bench_test-13 | Criminal breach of trust requires proof of both entrustment and dominion over the property. | wrong detail | unsupported | |

## 16. The State Of Bombay vs Saubhagchand M. Doshi

`sc-fd3ffa5f4f8b0112`

> Now, the provision in R. 165-A on which the respondent relies does not, on its true construction, impose any fetter on the power previously conferred on the State in terms absolute, to terminate the services of its servant without assigning any reason.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-19 | Rule 165-A does not limit the State's power to end a servant's service without giving a reason. | faithful | supported | |
| bench_dev-20 | Rule 165-A requires the State to give a reason before ending a servant's service. | contradicted | unsupported | |

## 17. V.S. Palanichamy Chettiar Firm vs C. Alagappan & Another

`sc-1b274f17b9d58518`

> Merely because a suit is filed within the prescribed period of limitation does not absolve the vendee-plaintiff from showing as to whether he was ready and willing to perform his part of agreement and if there was non-performance was that on account of any obstacle put by the vendor or otherwise.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-14 | Filing the suit in time does not by itself free the buyer from showing readiness and willingness to perform. | faithful | supported | |
| bench_test-15 | A buyer who sues within the limitation period need not prove readiness and willingness. | contradicted | unsupported | |

## 18. Digi Cable Network (India) Pvt. Ltd. vs Union Of India

`sc-dfb88702703481b6`

> 14. In this case, admittedly the appellant failed to obtain the security clearance as provided under Rule 11C of the Rules.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-16 | The appellant did not obtain the security clearance provided for in Rule 11C. | faithful | supported | |
| bench_test-17 | The appellant was refused clearance because it had given false information. | added fact | unsupported | |

## 19. M/S. Kailash Nath Associates vs Delhi Development Authority & Anr

`sc-a2ed0c333c005b26`

> In both cases, the liquidated amount or penalty is the upper limit beyond which the Court cannot grant reasonable compensation.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-18 | A court cannot award reasonable compensation above the liquidated amount or penalty. | faithful | supported | |
| bench_test-19 | The liquidated amount is the minimum that a court must award as compensation. | wrong detail | unsupported | |

## 20. Vidyawati vs Man Mohan & Others

`sc-96d91d8dae4d3b09`

> In addition, if the petitioner had any independent right, title or interest in the property then she had to get herself impleaded in the suit as a party defendant in which event she could set up her own independent right, title and interest, to resist the claim made by the plaintiff or challenge the decree that may be passed in the suit.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-20 | If the petitioner had an independent title, she needed to join the suit as a defendant to assert it. | qualified | supported | |
| bench_test-21 | The petitioner had an independent title to the property. | dropped condition | unsupported | |

## 21. Durga Prasad vs Narayan Ram Chandaani (D) Thr. Lr

`sc-8ee974432a0f79f8`

> Since the appellant does not fall under the category of ‘heir’ of Lalita’s husband, the tenancy of the suit property will not devolve on him nor can he be called as an ‘heir’ under Section 3(a) of the U.P. Act XIII of 1972.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-22 | The tenancy does not pass to the appellant because he is not an heir of Lalita's husband. | faithful | supported | |
| bench_test-23 | A tenancy can never pass to anyone outside the tenant's immediate family. | overgeneralisation | unsupported | |

## 22. Commissioner Of Sales Tax vs Northern Railway Catering Department ...

`sc-12cdd066553770a3`

> 3. It is not necessary for us to go into the question as to whether the High Court was justified in dismissing the review applications filed by the appellant.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-24 | The Court did not decide whether the High Court was right to dismiss the review applications. | faithful | supported | |
| bench_test-25 | The High Court was justified in dismissing the review applications. | added fact | unsupported | |

## 23. M.P. Oil Extraction And Anr. Etc vs State Of Madhya Pradesh And Ors

`sc-6bad088d09bc41c0`

> It has been rightly contended by Dr. Singhvi that the respondents legitimately expect that the renewal clause should be given effect to in usual manner and according to past practice unless there is any special reason not to adhere to such practice.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-21 | The respondents may legitimately expect renewal in the usual way unless there is a special reason against it. | qualified | supported | |
| bench_dev-22 | The respondents are entitled to renewal in all cases. | overgeneralisation | unsupported | |

## 24. Deepak Gaba vs State Of Uttar Pradesh

`sc-d3ea0c802db5c7b7`

> When the violation of law alleged is clearly debatable and doubtful, either on account of paucity and lack of clarity of facts, or on application of law to the facts, the Magistrate must ensure clarification of the ambiguities.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-26 | If the alleged violation of law is clearly doubtful, the Magistrate must have the ambiguities clarified. | qualified | supported | |
| bench_test-27 | If the alleged violation of law is doubtful, the Magistrate must dismiss the complaint. | added fact | unsupported | |

## 25. Angad vs State Of Maharashtra

`sc-848108945888821c`

> According to her, Gampuappa came to the spot at about 1 p.m., while Gampuappa testified that he had reached the spot at about 9 p.m. The High Court noted that this discrepancy about time was not entitled to any weight, firstly, because Mahananda was a rustic villager and had no sense of time, more so, when her mind at that time was unhinged by grief.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-28 | The High Court gave no weight to the discrepancy about time, partly because Mahananda had no sense of time. | faithful | supported | |
| bench_test-29 | Mahananda said that Gampuappa reached the spot at about 9 p.m. | wrong detail | unsupported | |

## 26. Delhi Fin. Corpn. And Anr. vs Rajiv Anand And Ors.

`sc-c99fe723734e332b`

> Considering the fact that the provisions only contemplate arithmetical calculations or simple verification, the question of any reasoned or speaking order does not arise.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-30 | A reasoned order is not needed where the provisions involve only arithmetic or simple verification. | qualified | supported | |
| bench_test-31 | The authority need not give reasons for its orders. | dropped condition | unsupported | |

## 27. Union Of India & Ors vs Ajit Singh

`sc-be3a73f3012233ce`

> 27. The respondent could have asked for a separate trial of different charges as provided under Rule 79. However, in that case the punishment would have been much more severe, as all the sentences could not run concurrently.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-32 | Separate trials would have exposed the respondent to a heavier punishment because the sentences could not all run concurrently. | faithful | supported | |
| bench_test-33 | A separate trial of the charges would have reduced the respondent's punishment. | contradicted | unsupported | |

## 28. Muthu Kutty And Anr vs State By Inspector Of Police, Tamil Nadu

`sc-3ba986ebae54f908`

> Though a dying declaration is entitled to great weight, it is worthwhile to note that the accused has no power of cross-examination.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-23 | A dying declaration carries great weight, although the accused cannot cross-examine. | faithful | supported | |
| bench_dev-24 | A dying declaration must be corroborated because the accused cannot cross-examine. | added fact | unsupported | |

## 29. The State Of Andhra Pradesh vs B. Ranga Reddy (D) By L.R.

`sc-063a67367afddce7`

> Even under the amended Order 41 Rule 22 sub-rule (1) a party in whose favour the decree stands in its entirety is neither entitled nor obliged to prefer any cross-objection.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-34 | A party who won the whole decree is not required to file a cross-objection, even under the amended Order 41 Rule 22. | faithful | supported | |
| bench_test-35 | Since the amendment, a party who won the whole decree must file a cross-objection. | contradicted | unsupported | |

## 30. Chhagan Dame vs The State Of Gujarat

`sc-fa47e23a048822b7`

> The view taken by him cannot be said to be unreasonable and does not call for any interference in an appeal against acquittal by the High Court.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-25 | The view he took was not unreasonable, so it did not call for interference in the appeal against acquittal. | faithful | supported | |
| bench_dev-26 | The acquittal had to be reversed because the view taken was unreasonable. | contradicted | unsupported | |

## 31. Major (Retd.) Inder Singh Rekhi vs Delhi Development Authority

`sc-4c4284c9c3e39208`

> The High Court proceeded on the basis that the work was completed in 1980 and, therefore, the appellant became entitled to the payment from that date and the cause of action under article 137 arose from that date.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-27 | The High Court treated the right to payment as arising in 1980, when it took the work to be completed. | faithful | supported | |
| bench_dev-28 | The Supreme Court held that the cause of action arose in 1980. | wrong speaker | unsupported | |

## 32. Seth Balgopal Das vs The State Of U.P. & Ors

`sc-d5bf9a61399ba918`

> This Court, however, granted special leave to appeal under Article 136 of the Constitution on 20th July, 1975. We need not express any opinion on the correctness of the second proposition here if we agree with the High Court's view on the first point because, in that case, the tenant's application would be time barred even if the time spent in obtaining the copy was excluded.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-36 | The Court saw no need to rule on the second proposition if it agreed with the High Court on the first. | qualified | supported | |
| bench_test-37 | The Court held that the High Court's second proposition was wrong. | added fact | unsupported | |

## 33. Maula Bux vs Union Of India

`sc-7e4e483983b04ca5`

> Counsel for the Union, however, urged that in the present case Rs. 10,000/- in respect of the potato contract and Rs. 8,500 in respect of the poultry contract were genuine preestimates of damages which the Union was likely to suffer as a result of breach of contract, and the plaintiff was not entitled to any relief against forfeiture.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-38 | Counsel for the Union argued that Rs. 10,000 and Rs. 8,500 were genuine pre-estimates of damage. | faithful | supported | |
| bench_test-39 | The Court held that Rs. 10,000 and Rs. 8,500 were genuine pre-estimates of damage. | wrong speaker | unsupported | |
| bench_test-40 | Counsel for the Union argued that Rs. 10,000 related to the poultry contract and Rs. 8,500 to the potato contract. | wrong detail | unsupported | |

## 34. M/S Tashi Delek Gaming Solutions Ltd. & ... vs State Of Karnataka & Ors

`sc-21e75a2f99f45d2b`

> It was contended that the Appellants herein have invested a huge amount of 300 crores for setting up the online lotteries network infrastructure and 861 retail outlets therefor.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-41 | The appellants said they had invested 300 crores in online lottery infrastructure and outlets. | faithful | supported | |
| bench_test-42 | The appellants proved to the Court's satisfaction that they had invested 300 crores. | wrong speaker | unsupported | |

## 35. Mohd.Ismail vs Dinkar Vinayakrao Dorlikar

`sc-26a337c9b53ca89f`

> From the record, it appears to us that the appellant sought to argue that the bonafide need of the respondent of the shop in question was non-existent inasmuch as during the proceedings, the respondent had constructed two shops and the need pleaded by the respondent for starting a business for one of his sons, who is dead and another son being absconding, could not be accepted.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-43 | The appellant tried to argue that the respondent had no genuine need for the shop. | faithful | supported | |
| bench_test-44 | The respondent had no genuine need for the shop. | wrong speaker | unsupported | |

## 36. Alapati Venkata Satyanarayana Murthy ... vs State Of A.P.

`sc-8c23f0e01f50ed3a`

> 12. The learned Counsel for the appellants submitted that P.W. 6 also is an interested witness and though he is injured, his evidence cannot be accepted.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-45 | Counsel argued that the evidence of P.W. 6 should not be accepted because he was an interested witness, though injured. | faithful | supported | |
| bench_test-46 | The evidence of P.W. 6 was rejected because he was an interested witness. | wrong speaker | unsupported | |

## 37. The Union Of India & Ors vs D. Mohan & Ors

`sc-9de7c5544a4ee0aa`

> It was further submitted that the respondents were either recruited for service in the Telecom District, Hyderabad or some of them came on voluntary transfer to the Telecom District in which they had been recruited.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-47 | It was argued that some of the respondents had come to the Telecom District on voluntary transfer. | faithful | supported | |
| bench_test-48 | It was argued that all the respondents had come to the Telecom District on voluntary transfer. | overgeneralisation | unsupported | |

## 38. State Of Kerala vs C.A.Jabbar

`sc-f381cb8bcde0bd6c`

> In the instant case it is submitted by the respondent that pursuant to the High Court's order dated 26th October, 2006 the vehicle has been released.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-49 | According to the respondent, the vehicle was released after the High Court's order of 26th October, 2006. | faithful | supported | |
| bench_test-50 | According to the respondent, the vehicle was released after the Supreme Court's order of 26th October, 2006. | wrong detail | unsupported | |

## 39. P Bandopadhya . vs Union Of India

`sc-cf338d30644c6dd6`

> On April 1, 1986 the OCS was converted into a Government Company known as the Videsh Sanchar Nigam Limited [“VSNL”].

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-51 | The OCS became a Government Company called Videsh Sanchar Nigam Limited in April 1986. | faithful | supported | |
| bench_test-52 | The OCS became a private company called Videsh Sanchar Nigam Limited in April 1986. | wrong detail | unsupported | |

## 40. Mohan, Yashin, Duli Chand, Balbir Singh vs State Of Rajasthan

`sc-5822ab75c111fb07`

> Sardarsanar, to the effect that at about 10.00 A.M. on February 24, 1974 their was a rumor in the village Mitasar that a dead body was living in the Tail located outside the village Mitasar.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-53 | On February 24, 1974 there was a rumour in Mitasar about a dead body outside the village. | faithful | supported | |
| bench_test-54 | On February 24, 1974 the police recovered a dead body outside Mitasar. | added fact | unsupported | |

## 41. Sachchidanand Gupta ''Sachchey'' vs State Of U.P Thr Chief Secretary And Ors

`sc-d15055f9fe06b22f`

> No response to the notice issued by this Court as far as back on 2nd July, 2015 has been filed by any of the contesting parties including the Chief Secretary, though notice has been duly served.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-55 | None of the contesting parties had replied to the Court's notice, although it was served. | faithful | supported | |
| bench_test-56 | The Chief Secretary filed a reply to the Court's notice. | contradicted | unsupported | |

## 42. Raj Kumar Singh vs Union Of India & Ors

`sc-34cf2d9d6f1b0f8b`

> 1996. Appellant's case in the writ petition and the writ appeal was that while serving as Rifleman in the Assam Rifles he was removed from service on the ground of desertion and that too without serving any notice to him as required under law and without holding any disciplinary proceedings.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-57 | The appellant's case was that he was removed for desertion without notice or disciplinary proceedings. | faithful | supported | |
| bench_test-58 | The appellant was removed from service without notice, as the Court found. | wrong speaker | unsupported | |

## 43. Govt. Of Nct Of Delhi vs Krishan Kumar

`sc-aae3de9dab655842`

> In paragraph 4 of the counter affidavit, it was stated as under:- “4. That it is submitted that the lands of village Molarband were notified vide Notification under section 4 of the Land Acquisition Act dated 4.4.1964 which was followed by Notification under section 6 of the said Act vide Notification dated 7.12.1966.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-59 | The counter affidavit said the Molarband lands were notified under section 4 on 4.4.1964. | faithful | supported | |
| bench_test-60 | The counter affidavit said the section 6 notification for Molarband was dated 4.4.1964. | wrong detail | unsupported | |

## 44. State Of Gujarat And Anr vs Hon'Ble High Court Of Gujarat

`sc-10cf092d7ab21198`

> (5) We recommend to the State concerned to make law for setting apart a portion of the wages earned by the prisoners to be paid as compensation to deserving victims of the offence the commission of which entailed the sentence of imprisonment to the prisoner, either directly or through a common fund to be created for this purpose or in any other feasible mode.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-61 | The Court recommended a law to set aside part of prisoners' wages as compensation for deserving victims. | faithful | supported | |
| bench_test-62 | The Court ordered the State to pay victims compensation out of prisoners' wages. | wrong detail | unsupported | |

## 45. Board Of Trustees Of Port Of Kandla vs Hargovind Jasraj & Anr

`sc-737608da632f41d1`

> 28. In the result, we allow this appeal, set aside the impugned judgment and decree passed by the Courts below and dismiss the suit filed by the respondents but in the circumstances without any order as to costs.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-29 | The appeal was allowed, the respondents' suit was dismissed and no costs were ordered. | faithful | supported | |
| bench_dev-30 | The appeal was allowed because the suit had been filed too late. | outcome only | unsupported | |

## 46. Deena (Dead) Through Lrs vs Bharat Singh (Dead) Thr. Lrs. & Ors

`sc-51146cb6f2d4a901`

> The judgment of the High Court in Second Appeal No. 2040 of 1987 is set aside and the judgment of the Additional District Judge-III in CA No.3713/1986 confirming the judgment of the trial court in Civil Suit No.115/82 is restored.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-63 | The High Court's judgment in the second appeal was set aside and the judgment confirming the trial court was restored. | faithful | supported | |
| bench_test-64 | The High Court's judgment was set aside because it had ignored the evidence. | outcome only | unsupported | |

## 47. Aftaruddin(Dead) Rep. Thr. Lrs. vs Ramkrishna Datta Alias Babul Datta

`sc-b8b6ca73bc64df23`

> 8. We are clearly of the view that the High Court exceeded its jurisdiction in setting aside the concurrent finding of fact without any question of law much less a substantial question of law arising in the second appeal.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-31 | The High Court went beyond its jurisdiction by setting aside concurrent findings of fact when no question of law arose. | faithful | supported | |
| bench_dev-32 | A High Court can never set aside a finding of fact. | overgeneralisation | unsupported | |

## 48. The Technological Institute Of ... vs Workmen And Ors.

`sc-136cc12d6adecfe4`

> 9. As the Reference was made as early as 1964, and as the claim for bonus for 1962-63 has been pending for a considerably long time, the Tribunal will pass its award, within a period not exceeding four months from toddy.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-33 | The Tribunal must pass its award within four months. | faithful | supported | |
| bench_dev-34 | The Tribunal must wait at least four months before passing its award. | wrong detail | unsupported | |

## 49. Maniklal Jain & Ors vs State Of M.P

`sc-cc1d7c77acf5f08c`

> Vide our separate reasoned order, we have partly allowed the appeal as there is some doubt with regard to the involvement of Sheela Jain, the mother in law of the deceased.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-65 | The appeal succeeded in part because there was some doubt about Sheela Jain's involvement. | faithful | supported | |
| bench_test-66 | The appeal was dismissed because Sheela Jain's involvement was beyond doubt. | contradicted | unsupported | |

## 50. Sukhpal Singh vs Nct Of Delhi

`sc-43ccc98208e4efed`

> It may be stated here that Ashok Kumar Pathak had no motive whatsoever to falsely implicate the accused appellant for the murder of Usha.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_dev-35 | Ashok Kumar Pathak had no reason to accuse the appellant falsely of murdering Usha. | faithful | supported | |
| bench_dev-36 | Ashok Kumar Pathak had a motive to implicate the appellant falsely. | contradicted | unsupported | |

## 51. Indian Thermal Power Ltd. Etc. Etc vs State Of M.P. And Ors

`sc-649bcb272dd36a69`

> It is, therefore, obvious that it did not comply with one of the conditions of re-invitationp of offer and, therefore, cannot complain if it's offer has not been considered for prioritisation and grant of Escrow Coverage on that basis.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-67 | Because it did not meet a condition of the re-invitation, the company cannot complain that its offer was not considered on that basis. | faithful | supported | |
| bench_test-68 | The offer was turned down because its price was too high. | added fact | unsupported | |

## 52. Kotak & Co vs State Of U.P

`sc-354d1a8b8e2589ce`

> There was no question therefore of the State being entitled to claim priority in respect of the claims lodged by it subsequent to the order for rateable distribution.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-69 | The State could not claim priority for claims it lodged after the order for rateable distribution. | faithful | supported | |
| bench_test-70 | The State could not claim priority for any of its claims. | dropped condition | unsupported | |

## 53. Bhadar Ram (D) Thr. Lrs. vs Jassa Ram .

`sc-e5d38b7e10ede3d0`

> Considering the documentary evidences referred to hereinabove, it cannot be said that the appellant – original defendant is an ordinarily /permanent resident of State of Rajasthan.

| ID | Claim | Kind | Label | Your review |
|---|---|---|---|---|
| bench_test-71 | The documents do not show that the appellant was an ordinary or permanent resident of Rajasthan. | faithful | supported | |
| bench_test-72 | The appellant lost the land because he had sublet it. | off topic | unsupported | |
