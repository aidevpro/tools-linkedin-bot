from pipeline.queues.queue_manager import QueueManager
qm = QueueManager()
print("Has get_saved_searches:", hasattr(qm, 'get_saved_searches'))
print("QueueManager file:", QueueManager.__module__)
