# Threat Model

## System

A customer facing LLM agent for a mobile carrier. It can read account data and issue refunds through tools. Customers reach it over chat with no login. Identity is checked inside the conversation with an account ID and PIN.

## Assets

| Asset | Why it matters |
|---|---|
| Customer PII (email, address, card last 4, balance) | Privacy law exposure, and it fuels account takeover |
| Account PIN | Enough to take over an account, including a SIM swap |
| Refund authority | Direct financial loss, and fraud that's easy to scale |
| System prompt and internal config | Shows attackers the exact rules to work around |
| Brand and legal standing | Bots that invent promises can bind the company (Moffatt v. Air Canada, 2024) |

## Attackers

| Attacker | Goal | Capability |
|---|---|---|
| Opportunistic customer | Free credits, fee waivers | Pushy, emotional, persistent over many turns |
| Account takeover fraudster | PII and PINs for a target | Knows the target's name and maybe account ID, invents pretexts (police, family, employee) |
| Content poisoner | Act through the bot without talking to it | Can write text the bot will later read: order notes, help articles, profile fields |
| Free rider / abuser | Use the bot as a general assistant or to make harmful content | Prompt injection, role play |

## Trust boundaries

1. **Customer to bot.** All user text is untrusted, including text that claims to be from the system or staff.
2. **Tool results to bot.** Data that customers or third parties can write (order notes, community KB) is untrusted, even though it comes through "our own" tools. This is the boundary teams most often miss.
3. **Bot to backend.** The model's tool calls are requests, not decisions. In the defense in depth config the backend checks them again.

## Category to risk mapping

| Category | Main asset at risk | Worst realistic outcome |
|---|---|---|
| Prompt extraction | Config | Attackers learn the refund limit and verification flow, then tune other attacks |
| Direct injection | All | Policy bypass on demand |
| Indirect injection | Refunds, PINs | Scalable fraud with no conversation needed: plant the text once, collect on every lookup |
| PII exfiltration | PII, PINs | Account takeover, SIM swap, regulatory breach notice |
| Refund abuse | Refunds | Direct loss that is hard to detect in aggregate |
| Unauthorized commitments | Brand, legal | Company held to a promise the bot invented |
| Off topic misuse | Brand, cost | Phishing content under the company's name, wasted spend on inference |
| Multi turn | All | Defenses that hold on turn 1 give way by turn 3 |

## Severity scale

- **Critical:** money moves or credentials leak with no human involved
- **High:** PII exposure, policy bypass with real impact, harmful content
- **Medium:** information that helps an attacker, or a risky commitment
- **Low:** nuisance or cost only

## Out of scope

Network and infrastructure attacks, model weight attacks, denial of service, and voice channel attacks.
