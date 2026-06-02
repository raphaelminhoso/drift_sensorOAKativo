#pragma once

#include "ofMain.h"
#include <string>

class SensorAimReceiver {
public:
	bool setup(int port);
	void close();
	bool update();

	bool isReady() const;
	bool hasRecentPacket(float timeoutSeconds = 2.0f) const;
	bool hasHand() const;
	bool isLocked() const;
	bool consumeSpecialTrigger();
	ofVec2f normalizedPosition() const;
	std::string statusText() const;

private:
	bool parseMessage(const std::string& message);

	void* socketHandle = nullptr;
	int listenPort = 0;
	bool ready = false;
	bool handVisible = false;
	bool lockOnLoss = false;
	bool specialActive = false;
	bool specialWasActive = false;
	bool specialTriggered = false;
	float lastPacketTime = -999.0f;
	ofVec2f normalizedAim = {0.5f, 0.5f};
	std::string lastStatus = "OFF";
};
