# Paiements et versements

Sentinya encaisse les achats de crédits d'analyse et les licences de données, puis reverse aux contributeurs
leur part des licences et aux partenaires leurs commissions. Plusieurs passerelles peuvent être actives en même
temps ; chaque organisation se voit proposer celles qui servent son pays, dans l'ordre fixé par l'équipe.

## Passerelles prises en charge

| Clé | Passerelle | Zone et devises | Encaissement | Versement |
| --- | --- | --- | --- | --- |
| `stripe` | Stripe Checkout | Monde, USD (cartes, portefeuilles) | Page Stripe hébergée | Stripe Connect (compte `acct_…`) |
| `wave` | Wave Business | Sénégal, Côte d'Ivoire et zone UEMOA, XOF | Lien Wave (application ou web) | Paiement vers un numéro Wave |
| `cinetpay` | CinetPay | UEMOA, CEMAC, RDC, Guinée : XOF, XAF, CDF, GNF, USD | Mobile money, carte | — |
| `paystack` | Paystack | Nigeria, Ghana, Kenya, Afrique du Sud | Carte, banque, mobile money | — |
| `flutterwave` | Flutterwave | Panafricain, nombreuses devises | Carte, mobile money, banque | Transferts mobile money et bancaires |
| `manual` | Virement bancaire | USD | Coordonnées affichées au payeur | Exécuté depuis la banque puis confirmé |
| `sandbox` | Bac à sable | Toutes | Page de démonstration, aucun débit | Toujours réussi |

Une passerelle n'apparaît que si ses clés sont présentes dans le fichier `.env`. L'équipe peut ensuite
l'activer ou la désactiver sans redémarrer, depuis **Administration › Paiements et versements**.

## Principes de sécurité

- **Aucune donnée de carte ne transite par Sentinya.** Le payeur est redirigé vers la page hébergée de la passerelle.
- **Les clés restent dans le `.env` du serveur**, jamais dans la base de données ni dans l'interface.
- **Chaque notification est authentifiée.**
  - Signature HMAC pour Stripe, Wave, Paystack et CinetPay.
  - Secret partagé pour Flutterwave.
  - Les signatures horodatées (Stripe, Wave, Paystack) de plus de 5 minutes sont refusées.
- **Chaque notification est dédupliquée**, par passerelle et par identifiant d'événement.
- **Aucune notification n'est crue sur parole.** Sentinya interroge ensuite l'API de la passerelle pour relire le statut.
  - Les droits ne sont livrés que si la devise correspond et si le montant est au moins égal au montant attendu.
  - Ils ne sont livrés qu'une seule fois, même si la notification et la page de retour arrivent au même instant.
  - Une réponse « payé » sans montant ni devise ne livre rien : le paiement reste en attente et sera revérifié.
- **Les décaissements suivent quatre règles :**
  - Ils sont réservés à l'équipe Sentinya.
  - Ils exigent une confirmation explicite.
  - Ils sont plafonnés par `SENTINYA_PAYOUT_MAX_USD`.
  - Ils sont protégés contre le double versement : chaque somme due est verrouillée en base par un seul virement.
  - Si la passerelle ne répond pas (délai, réseau, erreur 5xx), le virement reste « En cours » avec la mention
    « issue incertaine ». Vérifiez dans le tableau de bord de la passerelle, puis cliquez « Reçu » ou « Échec » :
    seul l'échec libère la somme pour un nouvel essai.
- **Une licence de données n'ouvre l'accès qu'une fois payée.**
  - Avant le paiement, l'API renvoie HTTP 402.
  - Ce comportement se règle avec `SENTINYA_REQUIRE_LICENSE_PAYMENT`.
  - La rémunération des contributeurs est calculée au moment du paiement.

## Configuration

1. Ouvrez un compte marchand chez chaque passerelle voulue et terminez sa vérification (KYC). Commencez en mode test.
2. Renseignez les clés dans `/opt/sentinya/.env` (la liste complète est dans [`.env.example`](../.env.example)), puis lancez `sudo sentinya restart`.
3. Déclarez l'adresse de notification dans le tableau de bord de chaque passerelle :

| Passerelle | Adresse à déclarer | Secret à recopier dans `.env` |
| --- | --- | --- |
| Stripe | `https://<domaine>/api/payments/webhooks/stripe` (événements `checkout.session.*`) | `SENTINYA_STRIPE_WEBHOOK_SECRET` (whsec_…) |
| Wave | `https://<domaine>/api/payments/webhooks/wave` | `SENTINYA_WAVE_WEBHOOK_SECRET` |
| CinetPay | Envoyée automatiquement avec chaque paiement (`notify_url`) | `SENTINYA_CINETPAY_SECRET_KEY` (vérifie l'en-tête `x-token`) |
| Paystack | `https://<domaine>/api/payments/webhooks/paystack` | `SENTINYA_PAYSTACK_WEBHOOK_SECRET` (sinon la clé secrète vérifie l'ancien en-tête) |
| Flutterwave | `https://<domaine>/api/payments/webhooks/flutterwave` | `SENTINYA_FLUTTERWAVE_WEBHOOK_HASH` |

4. Pour Stripe :
   - Utilisez une **clé restreinte** (`rk_…`), jamais une clé complète (`sk_…`). Droits nécessaires : Checkout Sessions en écriture et en lecture ; Transfers en écriture et Accounts en lecture si vous versez via Connect.
   - Abonnez le point de notification aux événements `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed` et `checkout.session.expired`.
   - La version d'API est figée sur `2026-11-18.endive` (`SENTINYA_STRIPE_API_VERSION`). Changez-la seulement après un essai en environnement de test.
   - Développez et testez dans un **sandbox Stripe** dédié (un pour le développement, un pour l'intégration continue), pas dans le mode test partagé du compte.
   - Versements Connect : les bénéficiaires ont des comptes connectés avec la configuration `recipient`. Avant chaque transfert, Sentinya vérifie que leur capacité `stripe_transfers` est active ; sinon, le versement est refusé sans rien envoyer.
5. Faites un paiement de test avec chaque passerelle, puis vérifiez qu'il apparaît « Réglé » dans la console.
6. Réglez les taux de change, les offres de crédits et le routage par pays depuis l'onglet **Réglages** de la console.

Si l'API est servie sur un autre domaine que l'interface, renseignez `SENTINYA_API_PUBLIC_URL`.

## Mode démonstration

`SENTINYA_PAYMENTS_SANDBOX=true` ajoute une passerelle fictive qui crédite sans argent réel. Elle sert aux
démonstrations et aux tests. Le script d'installation la laisse à `false` et affiche un avertissement si elle
est activée. Ne l'activez jamais sur une instance de production.

## Routage par pays

Les prix sont fixés en dollars US, puis convertis dans la devise de la passerelle au taux défini par l'équipe.
Pour XOF et XAF, le montant est arrondi au multiple de 5 supérieur. Ordre par défaut :

| Pays | Passerelles proposées, dans l'ordre |
| --- | --- |
| UEMOA (SN, CI, ML, BF, BJ, TG, NE, GW) | Wave, CinetPay, Flutterwave, Stripe, virement |
| CEMAC (CM, GA, CG, TD, CF, GQ) | CinetPay, Flutterwave, Stripe, virement |
| Nigeria, Ghana, Kenya, Afrique du Sud | Paystack, Flutterwave, Stripe, virement |
| Autres pays | Stripe, Flutterwave, virement |

## Rattrapage

Si une notification se perd, le bouton **Réconcilier** de la console revérifie auprès des passerelles tous
les paiements restés en attente. La page de retour du payeur fait la même vérification pour son paiement.

## Limites connues

- Les adaptateurs suivent la documentation publique de chaque passerelle.
  - Ils sont couverts par des tests automatisés contre des API simulées : signatures, rejeux, montants, versements.
  - Ils doivent être validés en mode test avec vos propres clés avant la mise en service.
- Les versements CinetPay et Paystack ne sont pas branchés. Utilisez Wave, Flutterwave, Stripe Connect ou le virement.
- Les obligations fiscales et réglementaires vous incombent, avec votre conseil :
  - facturation et TVA ;
  - réglementation BCEAO sur la monnaie électronique ;
  - lutte contre le blanchiment.
