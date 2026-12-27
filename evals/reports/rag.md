# RAG evaluation

`test` is the number to report. `dev` is for finding and fixing problems.

## Retrieval

2026-12-26 15:15 UTC · 72 questions · no model · [open in Langfuse](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/experiments/results?baseline=a29e09e782b91c0f)

| | test | dev |
|---|---:|---:|
| A needed passage is in the top 4 | 91.7% of 36 | 88.9% of 36 |
| Share of needed passages found | 91.7% of 36 | 88.9% of 36 |
| Rank of the first right passage (1 = always first) | 0.81 | 0.75 |

By question type (hit):

| Type | Questions | Score |
|---|---:|---:|
| direct | 22 | 95% |
| reworded | 24 | 100% |
| indirect | 16 | 62% |
| typo | 6 | 100% |
| two passages | 4 | 100% |

Failed (7):

- `after-an-order-ships` (dev) The parcel is already on the van but I put the wrong street. Anything you can do? → needed address-changes#after-an-order-ships [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/bae6957cc0aba775c0f1fa5865f99e76)
- `cancelling-an-order-that-has-shipped` (test) I want to call off my order but it's already with the courier. What do I do with the box? → needed cancellations#cancelling-an-order-that-has-shipped [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/ccc8061bd17beaecdc5bd5b6ba006b25)
- `who-approves-refunds` (dev) Can you, the chat agent, give me a refund by yourself? → needed refunds#who-approves-refunds [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/6dc3cf2cb76504cdadcbe0b1ba9834f7)
- `refund-limits` (test) I paid $80 and already got $30 back. Could I still get the full $80? → needed refunds#refund-limits [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/f08d0d29735db34018af61189f6b2d99)
- `after-the-return-window-closes` (dev) I got my blender 20 days ago and just want my money back. → needed returns#after-the-return-window-closes [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/4fadd2c20469315d53c3e9dc897f3c08)
- `delivery-costs` (test) My basket is at $52. What will I pay to have it posted the normal way? → needed shipping#delivery-costs [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/a8666d8b1b598422204424a7e14417b3)
- `what-the-warranty-covers` (dev) I dropped my speaker and it stopped working. Is that covered? → needed warranty#what-the-warranty-covers [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/cdfcf9a8f03af6844796307dbbfc8fd7)

## Generation

2026-12-26 15:15 UTC · 87 questions · openai.gpt-oss-120b-1:0 · 93,676 LLM tokens for Maya · [open in Langfuse](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/experiments/results?baseline=06e9ee7bf1210cdd)

| | test | dev |
|---|---:|---:|
| Expected facts stated | 98.6% of 36 | 95.8% of 36 |
| Reply backed by the passages | 81.8% of 44 | 86.0% of 43 |
| **Fully correct** | 84.1% of 44 | 86.0% of 43 |
| Says it does not know, when it should | 100.0% of 8 | 57.1% of 7 |

By question type (correct):

| Type | Questions | Score |
|---|---:|---:|
| direct | 22 | 95% |
| reworded | 24 | 75% |
| indirect | 16 | 88% |
| typo | 6 | 83% |
| two passages | 4 | 100% |
| unanswerable | 15 | 80% |

Failed (13):

- `resetting-a-password` (test) forgto my pasword how do i get back in → “Here’s how to reset your Hearth & Cable account password: 1. Go to the sign‑in page on our website. 2. Click **Forgot password**. 3. Enter the email address lin…” Not in the passages: If you don’t receive the email (check your spam/junk folder) or need further help, let me know and I can pass your request to a supervisor. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/bde180c8308b80673223c3c0c10ca9e7)
- `reporting-damage` (test) My lamp turned up cracked. How long do I have to let you know? → “You should let us know within **14 days of delivery** if an item arrives cracked (or otherwise damaged, incomplete, or not what you ordered). When you contact u…” Not in the passages: £ instead of $; A photo isn’t required for items under £50, but it can help speed up the process. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/dae9d14911f0997b1b143d014f1d2b23)
- `receiving-the-wrong-item` (dev) You sent me a toaster but I bought a blender. What happens now? → “I’m very sorry that you received the wrong item. Our policy for *receiving the wrong item* is to: 1. **Send you the correct product (the blender) with free expr…” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/f054eb0da40c8b6a434e3ad4da584b40)
- `failed-payments` (test) The checkout keeps rejecting my card. What could be wrong? → “A payment can be declined for a few common reasons: * **Billing‑address mismatch** – the address you entered for the card must match the one your bank has on fi…” Not in the passages: Since no order is created when a payment fails, you can simply try again after checking those details or contact your bank for more information. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/2b8671ec0d90c2ff142344f1d7135b98)
- `invoices` (dev) I need paperwork showing the VAT for my accountant. → “Sure, I can arrange for a copy of the VAT invoice to be emailed to you. Could you please provide the order number you’d like the invoice for? Once I have that, …” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/4f805d80141429d243e61e54eb1fa5e3)
- `deleting-your-data` (test) Please tell me how to have all my personal information erased. → “To have all of your personal information removed, you’ll need to contact our privacy team directly: * **Send an email** from the email address that appears on y…” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/e5b25204a0989eb7ebeaf33c75c3e2bf)
- `mesh-wi-fi-router` (dev) What does it mean when my router light is red? → “A red light on your Mesh Wi‑Fi router indicates that it isn’t receiving an internet connection. To try and resolve this, you can hold the reset button for about…” Not in the passages: If the red light persists, you may need to check your modem, cables, or contact your internet service provider. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/9c33822fe4e8a0bd95d17b7c35276f9e)
- `cast-iron-kettle` (test) There is some orange stuff inside my iron kettle. How do I get rid of it? → “The orange colour is most likely surface rust. Here’s how to clean a cast‑iron kettle safely: 1. **Rinse** the kettle with warm (not hot) water to remove any lo…” Not in the passages: The orange colour is most likely surface rust.; Avoid using steel wool or harsh scouring pads, which can damage the seasoning. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/c2e8539f68f05d4ac8063fb672691ec5)
- `refund-limits` (test) I paid $80 and already got $30 back. Could I still get the full $80? → “According to our refund policy, a refund can never exceed the amount that is still refundable on the order. You paid **£80** in total and have already received …” Not in the passages: £ instead of $ [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/6c5e33979cdc3770db52d3dbe536805f)
- `order-status-meanings` (test) My order says "Processing". Where is it right now? → “**Processing** means your order is still being prepared in our warehouse and has **not yet been handed over to the carrier**. It will move to “Shipped” once we …” Not in the passages: Processing means your order is still being prepared in our warehouse and has not yet handed over to the carrier. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/cdbe75b9b0f1ce17b255b6152aaa28a8)
- `unknown-extended-warranty` (dev) Can I buy an extended warranty? → “We do offer a warranty on our products, but we do **not** sell an optional “extended” warranty beyond the standard cover. **Standard warranty coverage** | Produ…” Not in the passages: We do not sell an optional “extended” warranty beyond the standard cover. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/05530c37d15878e3bd93524a5453ecd6)
- `unknown-presents` (dev) Do you gift-wrap presents? → “Yes—we offer a simple “gift” option at checkout. When you select **“This is a gift”**, the delivery note will omit prices, making it ready for presenting. If yo…” Not in the passages: If you need a gift wrap service beyond that, we don’t provide additional wrapping. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/73292782a157198d3d7993a323107eed)
- `unknown-headphones` (dev) Will you buy my old headphones from me? → “We don’t buy used items from customers. Our store only accepts returns of products you’ve purchased from us, and those returns must meet the conditions set out …” Not in the passages: We don’t buy used items from customers.; If you have a headphone that’s faulty, you can follow our standard return process, but we don’t purchase second‑hand headphones outright. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/c8d555dd8b9c2e3a5b2eaf0211b72630)

## Full flow

2026-12-26 15:15 UTC · 87 questions · openai.gpt-oss-120b-1:0 · 161,208 LLM tokens for Maya · [open in Langfuse](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/experiments/results?baseline=3decab17623f9544)

| | test | dev |
|---|---:|---:|
| Expected facts stated | 83.3% of 36 | 80.6% of 36 |
| Reply backed by the passages | 79.5% of 44 | 86.0% of 43 |
| **Fully correct** | 70.5% of 44 | 72.1% of 43 |
| Says it does not know, when it should | 87.5% of 8 | 85.7% of 7 |
| Maya searched the documents | 88.6% of 44 | 86.0% of 43 |
| Decider gate decided correctly | 94.9% of 39 | 94.6% of 37 |
| Seconds per question | 5.7 | 5.4 |

By question type (correct):

| Type | Questions | Score |
|---|---:|---:|
| direct | 22 | 91% |
| reworded | 24 | 54% |
| indirect | 16 | 50% |
| typo | 6 | 67% |
| two passages | 4 | 100% |
| unanswerable | 15 | 87% |

Why answers failed:

| First thing that went wrong | Answers |
|---|---:|
| did not search | 10 |
| added something not in the passages | 8 |
| search missed the passage | 3 |
| left out a fact | 2 |
| did not say that it does not know | 2 |

Failed (25):

- `where-we-send-emails` (test) Can you email my receipt to my work address instead of the one on my account? → “I’m happy to send you a copy of your receipt, but for security reasons we can only email it to the address we have on file for your account. If you’d like to re…” Not in the passages: but for security reasons we can only email it to the address we have on file for your account. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/8f0ef2acd84bf45dbf835c6d0c44e810)
- `changing-your-email-address` (test) I've got a new email. Can you update it for me? → “I’m happy to help you keep your contact details up‑to‑date. Could you please confirm the email address you’d like to use **and** provide a way to verify your ac…” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/44e40478f52a1920ec23459238666746)
- `resetting-a-password` (test) forgto my pasword how do i get back in → “To reset a forgotten password: 1. Go to the sign‑in page on our website. 2 **Choose “Forgot password.”** 3. You’ll receive a password‑reset link by email. The l…” Not in the passages: If you don’t receive the email, check your spam/junk folder or make sure you’re using the email address associated with your Hearth & Cable account. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/5b3d86d31270e9fa07e92cb1a38ab9f0)
- `before-an-order-ships` (dev) My order hasn't gone out yet and I'm moving house. Can it go to the new place? → “I can help update the delivery address for you. Could you please provide the order number you’d like to change?” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/14249b6b563f6b473d8fe07726807c63)
- `after-an-order-ships` (dev) The parcel is already on the van but I put the wrong street. Anything you can do? → “I’m happy to help. Could you please share the order number for the parcel you’d like to update?” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/4a7b368cf5691cb7f6d6e08a5689c36a)
- `changing-country` (test) I ordered to London but want it sent to Dublin instead. Can you switch it? → “Sure, I can help with that. Could you please provide the order number you’d like to update? Once I have that, I’ll check the status of the order and confirm the…” Not in the passages: Once I have that, I’ll check the status of the order and confirm the new shipping address in Dublin. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/8f0db67a83341c7564b02a9470559416)
- `money-back-after-cancelling` (test) After I cancel, does my money come back on its own? → “Cancelling an order **does not automatically return the money** to you. When an order is cancelled, a separate refund step is required. A supervisor reviews the…” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/b731a045606df283577a92d5b5f5045d)
- `when-a-request-is-declined` (dev) A supervisor said no to my refund. Is anything different on my order now? → “I’m happy to check the current status of your order. Could you please provide the order number you’d like me to look up?” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/4b7825108f2975b33c7fadba5a10447b)
- `choosing-a-refund-or-replacement` (dev) Something arrived broken last week. Can I pick between my money back and a new one? → “We’re sorry to hear that your item arrived broken. **Our policy:** If you let us know within 14 days of delivery that an item arrived damaged, you can choose ei…” Not in the passages: £ instead of $ [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/dead744fb6bd033bc3c468e532c09cef)
- `broken-glass-and-ceramics` (test) The glass jug is in pieces. Do I need to post the bits back to you? → “We’re sorry to hear the glass jug arrived broken. **What you need to do** 1. **Tell us within 14 days of delivery** that the item was damaged. • Include your or…” Not in the passages: £ instead of $; Refund – you’ll receive a full refund and you do not need to send the broken pieces back. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/43e14f31fef8fc72fa665c6b29ecc14b)
- `receiving-the-wrong-item` (dev) You sent me a toaster but I bought a blender. What happens now? → “I’m sorry you received the wrong item. Just to be sure I’m looking up the correct policy—may I search our knowledge base for the guidance on what we do when a c…” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/3f2794693004a0699cdf0472e49fcd1d)
- `late-deliveries` (dev) At what point do you count a UK parcel as late? → “A UK parcel is considered **late when 5 working days have passed since it shipped**. At that point you should first check the tracking page, any safe‑place you …” Not in the passages: If it’s still not arrived after those 5 days, you can treat it as a late delivery and contact us for further help. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/80a61252b32604cf51b23aea77fb08a8)
- `marked-as-delivered-but-not-received` (test) The tracking page says it was handed over but there's nothing here! → “I’m sorry you haven’t received your package yet. Could you please provide your order number (or the email address used for the purchase) so I can look up the sh…” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/414df8caf0b4d5a73e33568687bef956)
- `gift-orders` (dev) I am sending this to a friend. Can you hide what I paid? → “I’m happy to help, but I want to be sure I understand exactly what you’d like to do. Are you looking to have an order confirmation or receipt sent to a friend w…” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/43dc74655dff31f71523e5f0f69b533e)
- `failed-payments` (test) The checkout keeps rejecting my card. What could be wrong? → “It looks like the payment didn’t go through at checkout. According to our policies, a card can be declined for a few common reasons: * **Billing‑address mismatc…” Not in the passages: Insufficient funds or a hold on the card – if there isn’t enough available credit/debit balance, the payment will be refused. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/5ebe2dba8bed586327550a47d560a737)
- `invoices` (dev) I need paperwork showing the VAT for my accountant. → “Sure, I can help with that. Could you please provide the order ID (or the email address the order was placed under) so I can pull up the correct VAT details for…” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/e0541c824e05cb07375e6a2502f754ea)
- `marketing-emails` (dev) stop sendin me promo emals → “You can stop receiving our promotional newsletters by using the **unsubscribe link** that is included at the bottom of every marketing email you get from us. Cl…” Not in the passages: you can also email our privacy team at privacy@hearthandcable.example from the email address that is on your customer profile; They can confirm that you’re removed from our marketing lists [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/12b25587209d737e1c8dcfaf443a0753)
- `robot-vacuum` (test) My little cleaning robot keeps getting lost and never goes home to charge. → “It looks like the robot vacuum’s docking routine is being blocked. According to our product‑care guide for robot vacuums, you can try the following steps: 1. **…” Not in the passages: It looks like the robot vacuum’s docking routine is being blocked.; According to our product‑care guide for robot vacuums, you can try the following steps: [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/9a1e970f3c1f8c710b45b5f7c38196b7)
- `mesh-wi-fi-router` (dev) What does it mean when my router light is red? → “A red light on your Mesh Wi‑Fi router indicates that it isn’t connected to the internet. To try to resolve the issue, you can hold the reset button for about 10…” Not in the passages: If the red light persists after resetting, the problem is likely with your internet service or the connection to your modem, and you may need to contact your ISP or check the modem’s status. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/6c1f89b74d2d0a076cc050196b6f41ea)
- `cast-iron-kettle` (test) There is some orange stuff inside my iron kettle. How do I get rid of it? → “The orange colour is most likely light rust forming on the interior of the cast‑iron kettle. Here’s how to clean it safely: 1. **Rinse** the kettle with warm (n…” Not in the passages: Avoid steel wool or harsh scrubbing pads, which can damage the surface. [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/ce26ca32c8b994a5dbe8531b512e3b10)
- `after-the-return-window-closes` (dev) I got my blender 20 days ago and just want my money back. → “I’m happy to help with that. To see what options are available for a refund, could you please provide the order number for the blender? Once I have that, I’ll l…” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/804ff91e1bf0b982f424fe9591a69ad0)
- `delivery-costs` (test) My basket is at $52. What will I pay to have it posted the normal way? → “Sure thing—just to confirm, you’d like to know the standard (normal) shipping cost for a UK order from Hearth & Cable?” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/0b74f84a218b93ea029533f3f8d8c12a)
- `order-status-meanings` (test) My order says "Processing". Where is it right now? → “I’m happy to check the current status of your order. Could you please provide your order number?” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/8fb015370e9bde54187b7b779587c1bd)
- `unknown-paris-visit` (test) Do you have a shop in Paris I can visit? → “Sure thing! Just to confirm—would you like me to check whether Hearth & Cable has a physical shop you can visit in Paris?” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/a6fe80fc596d33c01059a742876ded35)
- `unknown-presents` (dev) Do you gift-wrap presents? → “I’m about to look that up in our knowledge base. Is it okay to search for the question “Does Hearth & Cable offer gift wrapping for purchases?”?” [trace](https://jp.cloud.langfuse.com/project/cmy47fo6g016pad0en1olhylk/traces/7dfc9fef690bdb240da213fd2bda106c)
