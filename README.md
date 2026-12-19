# Solar-Analyzer

This project contains a simple utility to analyze data collected while following the Instructable **MQTT Manager: Monitor and Control a Solar-Powered IoT Station With Raspberry Pi Pico W** ([temporary link](https://www.instructables.com/editor/E9XVIRVMX82SSLB)). It demonstrates some of the data analysis possibilities offered by **MQTT Manager**.

**MQTT Manager** is an application for iPhone, iPad, Mac, and Apple Watch that lets you monitor and control devices communicating through MQTT.

Instead of developing a dedicated application for every IoT project, you can use MQTT Manager to build your own Scenes. Simply connect to an MQTT broker, add and configure Widgets, and organize them into Scenes and Pages.

**MQTT Manager is available on the App Store:**

- [iPhone, iPad, Apple Watch – MQTT Manager](https://apps.apple.com/app/id1329172136)
- [Mac – MQTT Manager](https://apps.apple.com/app/id1329172136)

MQTT Manager is a paid application. Please check the App Store listing for current pricing and availability in your region.

The **Logged Data Graph** Widget can export collected measurements to a CSV file. In this project, the file contains voltage and current measurements for the solar panel, battery, and device load.

**Solar-Analyzer** processes this CSV file to calculate the battery charge balance and generate an hourly graph showing the power produced by the solar panel and consumed by the device.