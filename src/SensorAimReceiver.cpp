#include "SensorAimReceiver.h"

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#else
#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>
#endif

#include <sstream>
#include <vector>

namespace {

std::vector<std::string> splitCsv(const std::string& message) {
	std::vector<std::string> parts;
	std::stringstream stream(message);
	std::string item;
	while (std::getline(stream, item, ',')) {
		parts.push_back(item);
	}
	return parts;
}

float parseFloatOr(const std::string& text, float fallback) {
	try {
		return std::stof(text);
	} catch (...) {
		return fallback;
	}
}

int parseIntOr(const std::string& text, int fallback) {
	try {
		return std::stoi(text);
	} catch (...) {
		return fallback;
	}
}

} // namespace

bool SensorAimReceiver::setup(int port) {
	close();
	listenPort = port;

#ifdef _WIN32
	static bool wsaStarted = false;
	if (!wsaStarted) {
		WSADATA data;
		if (WSAStartup(MAKEWORD(2, 2), &data) != 0) {
			lastStatus = "WSA_ERROR";
			return false;
		}
		wsaStarted = true;
	}

	SOCKET sock = ::socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
	if (sock == INVALID_SOCKET) {
		lastStatus = "SOCKET_ERROR";
		return false;
	}

	u_long nonBlocking = 1;
	ioctlsocket(sock, FIONBIO, &nonBlocking);
#else
	int sock = ::socket(AF_INET, SOCK_DGRAM, 0);
	if (sock < 0) {
		lastStatus = "SOCKET_ERROR";
		return false;
	}
	fcntl(sock, F_SETFL, fcntl(sock, F_GETFL, 0) | O_NONBLOCK);
#endif

	sockaddr_in address {};
	address.sin_family = AF_INET;
	address.sin_addr.s_addr = htonl(INADDR_ANY);
	address.sin_port = htons(static_cast<unsigned short>(port));

	if (::bind(
#ifdef _WIN32
			sock,
#else
			sock,
#endif
			reinterpret_cast<sockaddr*>(&address),
			sizeof(address)) != 0) {
#ifdef _WIN32
		closesocket(sock);
#else
		::close(sock);
#endif
		lastStatus = "BIND_ERROR";
		return false;
	}

	socketHandle = reinterpret_cast<void*>(
#ifdef _WIN32
		static_cast<uintptr_t>(sock)
#else
		static_cast<intptr_t>(sock)
#endif
	);
	ready = true;
	lastStatus = "WAITING";
	return true;
}

void SensorAimReceiver::close() {
	if (!socketHandle) {
		return;
	}

#ifdef _WIN32
	SOCKET sock = static_cast<SOCKET>(reinterpret_cast<uintptr_t>(socketHandle));
	closesocket(sock);
#else
	int sock = static_cast<int>(reinterpret_cast<intptr_t>(socketHandle));
	::close(sock);
#endif

	socketHandle = nullptr;
	ready = false;
	lastStatus = "OFF";
}

bool SensorAimReceiver::update() {
	if (!ready || !socketHandle) {
		return false;
	}

	bool received = false;
	char buffer[512] = {};

	while (true) {
#ifdef _WIN32
		SOCKET sock = static_cast<SOCKET>(reinterpret_cast<uintptr_t>(socketHandle));
		const int bytes = recvfrom(sock, buffer, sizeof(buffer) - 1, 0, nullptr, nullptr);
		if (bytes == SOCKET_ERROR) {
			const int error = WSAGetLastError();
			if (error != WSAEWOULDBLOCK) {
				lastStatus = "RECV_ERROR";
			}
			break;
		}
#else
		int sock = static_cast<int>(reinterpret_cast<intptr_t>(socketHandle));
		const int bytes = recvfrom(sock, buffer, sizeof(buffer) - 1, 0, nullptr, nullptr);
		if (bytes < 0) {
			break;
		}
#endif

		buffer[bytes] = '\0';
		received = parseMessage(buffer) || received;
	}

	return received;
}

bool SensorAimReceiver::parseMessage(const std::string& message) {
	const auto parts = splitCsv(message);
	if (parts.size() < 5) {
		return false;
	}

	const std::string& status = parts[0];
	const float x = ofClamp(parseFloatOr(parts[1], normalizedAim.x), 0.0f, 1.0f);
	const float y = ofClamp(parseFloatOr(parts[2], normalizedAim.y), 0.0f, 1.0f);
	const float confidence = ofClamp(parseFloatOr(parts[3], lastConfidence), 0.0f, 1.0f);
	const bool special = parseIntOr(parts[4], 0) != 0;
	const float depth = parts.size() >= 7 ? parseFloatOr(parts[6], lastDepthMeters) : lastDepthMeters;

	normalizedAim.set(x, y);
	lastPacketTime = ofGetElapsedTimef();
	lastConfidence = confidence;
	lastDepthMeters = depth;
	packetsReceived++;
	handVisible = status == "HAND" || status == "BODY";
	lockOnLoss = status == "LOST";
	lastStatus = handVisible ? status : (lockOnLoss ? "LOCK" : status);

	specialActive = special && handVisible;
	if (specialActive && !specialWasActive) {
		specialTriggered = true;
	}
	specialWasActive = specialActive;
	return true;
}

bool SensorAimReceiver::isReady() const {
	return ready;
}

bool SensorAimReceiver::hasRecentPacket(float timeoutSeconds) const {
	return ready && (ofGetElapsedTimef() - lastPacketTime) <= timeoutSeconds;
}

bool SensorAimReceiver::hasHand() const {
	return hasRecentPacket() && handVisible;
}

bool SensorAimReceiver::isLocked() const {
	return hasRecentPacket() && !handVisible && lockOnLoss;
}

bool SensorAimReceiver::isSpecialActive() const {
	return hasRecentPacket() && specialActive;
}

bool SensorAimReceiver::consumeSpecialTrigger() {
	const bool result = specialTriggered;
	specialTriggered = false;
	return result;
}

ofVec2f SensorAimReceiver::normalizedPosition() const {
	return normalizedAim;
}

float SensorAimReceiver::depthMeters() const {
	return lastDepthMeters;
}

float SensorAimReceiver::confidence() const {
	return lastConfidence;
}

int SensorAimReceiver::packetCount() const {
	return packetsReceived;
}

std::string SensorAimReceiver::statusText() const {
	if (!ready) {
		return lastStatus;
	}
	if (!hasRecentPacket()) {
		return "WAITING";
	}
	if (handVisible && lastDepthMeters > 0.0f) {
		return lastStatus + " " + ofToString(lastDepthMeters, 2) + "m";
	}
	return lastStatus;
}
