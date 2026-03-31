"""Flask 服务器 - 接收钉钉回调"""
from flask import Flask, request, jsonify
from loguru import logger
from message_handler import MessageHandler
from dingtalk_client import DingtalkClient

app = Flask(__name__)
handler = MessageHandler()
dingtalk = DingtalkClient()


@app.route('/api/dingtalk/callback', methods=['POST'])
def dingtalk_callback():
    """钉钉机器人回调接口"""
    try:
        # 验证签名
        timestamp = request.headers.get('timestamp', '')
        sign = request.headers.get('sign', '')

        if not dingtalk.verify_sign(timestamp, sign):
            return jsonify({'error': '签名验证失败'}), 403

        # 处理消息
        data = request.json
        handler.handle_message(data)

        return jsonify({'success': True})

    except Exception as e:
        logger.error(f"回调处理失败: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/health', methods=['GET'])
def health():
    """健康检查"""
    return jsonify({'status': 'ok'})


if __name__ == '__main__':
    from config import Config
    app.run(host='0.0.0.0', port=Config.SERVER_PORT, debug=False)
