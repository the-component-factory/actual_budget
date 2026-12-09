# Actual Budget for Home Assistant

A Home Assistant custom integration for [Actual Budget](https://actualbudget.org), the local-first personal finance app.

## Features

Home Assistant adds a service device for each Actual budget. Each open account and each category gets its own device below the budget device.

The budget device has this sensor:

- **Total balance**: the sum of the balances of all open accounts, on-budget and off-budget. This is **All accounts** in Actual.

Each account device has this sensor:

- **Balance**: the balance of the account.

Each category device has these sensors:

- **Budgeted**: the amount that you budgeted for the category in the current month. Disabled by default.
- **Spent**: the sum of the transactions of the category in the current month. Spending is negative. Disabled by default.
- **Balance**: the money that is left in the category. This is the **Balance** column of the budget in Actual. It includes the money that rolls over from earlier months.

All sensors are diagnostic entities. Home Assistant does not add them to the default dashboard.

The sensors use the currency that you set in Actual. When the budget has no currency, they use the currency of Home Assistant.

The integration supports envelope budgets and tracking budgets. It only reads the budget. It never changes it.

## How it works

Actual has no API for budget data. The Actual server stores the budget file and the changes that each Actual app makes to it. The integration works like an Actual app: at startup it downloads the budget file, and then it gets the new changes from the server every 5 minutes. It computes the balances with the same formulas as Actual.

The integration keeps the budget in memory. At each restart of Home Assistant, it downloads the budget again.

## Installation

### Marketplace

1. In Home Assistant, go to **Settings** > **Marketplace**.
2. Add `https://github.com/the-component-factory/actual_budget` as a custom repository with the type **Integration**.
3. Install **Actual Budget**.

### Manual

Copy `custom_components/actual_budget` into the `custom_components` folder of your Home Assistant configuration. Then restart Home Assistant.

## Configuration

The integration uses an API key of the budget. To create one:

1. Open Actual and go to **Settings** > **Security** > **API keys**.
2. Select **Add key**, enter a name, and select the budget.
3. Copy the key. Actual shows it only once.

Then go to **Settings** > **Devices & services** > **Add integration** and select **Actual Budget**. Enter:

- **URL**: the address of the Actual server, for example `http://192.168.1.2:5006`. If Actual runs in a subfolder, add it to the URL.
- **API key**: the key that you created.
- **Advanced settings** > **Verify SSL certificate**: turn this off if the Actual server uses HTTPS with a self-signed certificate.

If the key has access to more than one budget, select the budget. To add another budget, add the integration again.

If the budget uses end-to-end encryption, enter the encryption password of the budget.

To change the URL later, go to **Settings** > **Devices & services**, select **Actual Budget**, select the three dots next to the entry, and then select **Reconfigure**.

## Supported versions

The integration needs Actual 26.12.0 or newer, which added API keys.

## Use cases

- Show the balances of your accounts on a dashboard.
- Get a notification when a category is overspent.
- Track the money that is left for groceries this month.
- Keep a history of your net worth with the statistics of Home Assistant.

## Examples

The entity IDs below are for a budget named "My Budget" with the category "Groceries". Your entity IDs use the names of your budget, accounts and categories.

### Send a notification when a category is overspent

```yaml
automation:
  - alias: "Notify when groceries are overspent"
    triggers:
      - trigger: numeric_state
        entity_id: sensor.my_budget_groceries_balance
        below: 0
    actions:
      - action: notify.notify
        data:
          message: >
            Groceries are overspent by
            {{ states('sensor.my_budget_groceries_balance') | float | abs }}
            {{ state_attr('sensor.my_budget_groceries_balance', 'unit_of_measurement') }}.
```

### Show the money that is left for groceries

```yaml
type: gauge
entity: sensor.my_budget_groceries_balance
name: Groceries left
min: 0
max: 500
```

## Limitations

- The integration does not show income categories, because Actual does not budget income in an envelope budget.
- The category sensors show the current month in the time zone of Home Assistant.
- When you rename an account or a category in Actual, the integration renames its device. The entity IDs stay the same.
- The sensors of a hidden category are disabled by default. A category that you hide after setup keeps its sensors.
- A closed account has no device. When you close or delete an account, or delete a category, the integration removes its device and sensors.
- The integration downloads the full budget at each restart of Home Assistant. A large budget takes more time to load.
- The integration does not support Actual servers without API keys, such as older versions, and it does not sign in with a password or OpenID.

## Troubleshooting

### Failed to connect

Home Assistant cannot reach the Actual server. Do these checks:

1. Make sure that Actual runs. Open `<URL>/info` in a browser. You must see a JSON reply with the version.
2. Make sure that the URL includes the port, for example `5006`, and the subfolder, if you use one.
3. If the Actual server uses HTTPS with a self-signed certificate, turn off **Verify SSL certificate** in the advanced settings.

### Invalid authentication

The Actual server rejected the API key. Do these checks:

1. Make sure that Actual is version 26.12.0 or newer.
2. Make sure that the key still exists in **Settings** > **Security** > **API keys**.
3. Make sure that the key has access to the budget.

If the key or the encryption password stops working after setup, Home Assistant asks you for a new key. Go to **Settings** > **Devices & services** and follow the prompt on the Actual Budget card.

### The balances are not correct

The integration computes the balances itself. If a balance in Home Assistant is not the same as in Actual, open an issue with the diagnostics of the entry. The diagnostics do not include names or amounts.

## Removal

1. Go to **Settings** > **Devices & services** and select **Actual Budget**.
2. Select the three dots next to the entry, and then select **Delete**.
3. Optional: to remove the integration files, go to **Settings** > **Marketplace**, open **Actual Budget**, and select **Remove**. Then restart Home Assistant.
4. Optional: revoke the API key in **Settings** > **Security** > **API keys** in Actual.

Your budget stays in Actual.
